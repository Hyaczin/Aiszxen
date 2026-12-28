"""Intent validation: the only path from a plan (or an LLM) to an executable action.

Validation is intentionally paranoid. A candidate that fails any check is rejected with a human-readable
reason; it is never "fixed up" silently. Targets are re-checked against the engagement scope here and
again by the process scope guard immediately before execution.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from ipaddress import ip_address
from typing import Any, Callable
from urllib.parse import parse_qsl, unquote, urlparse, urlunparse

from aiszx.core.config import OffensiveConfig
from aiszx.core.errors import ValidationError
from aiszx.offensive.models import (
    INTENT_TYPES,
    IntentCandidate,
    IntentTypeSpec,
    RISK_ORDER,
    is_safe_host,
    is_safe_path,
)

BLOCKED_METADATA_HOSTS = {"169.254.169.254", "metadata.google.internal", "metadata", "instance-data"}
SAFE_MODULES = "exploit_check/exploit_run module must be one of offensive.exploit_modules values"
ALLOWED_PROTOCOLS = ("smb", "ldap", "winrm", "ssh", "ftp", "mssql", "mysql")
NSE_ENUM_TYPES = ("ssh_enum", "ldap_enum", "mysql_enum", "nfs_enum", "redis_enum",
                  "mongodb_enum", "smtp_enum", "mssql_enum", "rdp_enum", "rpc_enum")
ALLOWED_MSF_OPTIONS = {
    "RHOSTS", "RPORT", "TARGETURI", "URI", "SSL", "VHOST", "DOMAIN", "USERNAME", "PASSWORD",
    "SMBUser", "SMBPass", "SMBDomain", "CMD", "LHOST", "LPORT", "PAYLOAD", "TARGET",
}
ALLOWED_MSF_PAYLOADS = {"cmd/unix/generic", "cmd/windows/generic"}
LATERAL_COMMANDS = {"whoami", "hostname", "id", "ipconfig", "pwd", "systeminfo"}
SAFE_VALUE = re.compile(r"^[A-Za-z0-9_./:@?=&%+\-\[\]{} ]{1,512}$")
SAFE_USER = re.compile(r"^[A-Za-z0-9._@\\\-]{1,128}$")
SAFE_MODULE = re.compile(r"^[A-Za-z0-9_./\-]{1,200}$")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class IntentRejected(ValidationError):
    pass


@dataclass
class Bounds:
    max_intents: int
    max_intents_per_type: int
    max_duration_seconds: int
    max_phase_seconds: int
    max_attempts: int


@dataclass
class ValidatedIntent:
    candidate: IntentCandidate
    target: str
    payload: dict[str, Any]
    risk: str
    phase: str
    approval_required: bool
    warnings: list[str] = field(default_factory=list)


class IntentValidator:
    def __init__(self, config: OffensiveConfig, *, is_in_scope: Callable[[str], bool],
                 exists_asset: Callable[[str], bool] | None = None) -> None:
        self.config = config
        self.is_in_scope = is_in_scope
        self.exists_asset = exists_asset or (lambda _key: True)

    def validate(self, candidate: IntentCandidate, *, mode: str) -> ValidatedIntent:
        spec = INTENT_TYPES.get(candidate.type)
        if spec is None:
            raise IntentRejected(f"unknown intent type {candidate.type!r}")
        if candidate.type in self.config.blocked_intent_types:
            raise IntentRejected(f"intent type {candidate.type!r} is blocked by configuration")
        if self.config.allowed_intent_types and candidate.type not in self.config.allowed_intent_types:
            raise IntentRejected(f"intent type {candidate.type!r} is not in offensive.allowed_intent_types")
        if spec.enabled_setting:
            enabled = bool(getattr(self.config, spec.enabled_setting))
            if not enabled:
                raise IntentRejected(
                    f"{candidate.type} requires offensive.{spec.enabled_setting}=true; it is currently disabled")
        if candidate.type == "persistence":
            raise IntentRejected("persistence is not implemented and is blocked")
        if candidate.type in ("custom_command", "custom_poc") and not self.config.sandbox.enabled:
            raise IntentRejected(f"{candidate.type} is a novel, sandbox-only action; "
                                 "enable offensive.sandbox.enabled to run it")

        target = self._target(candidate.type, candidate.target)
        payload = self._payload(candidate.type, candidate.payload, target)
        self._check_scope(target, candidate.type)
        self._check_refs(candidate)
        if candidate.confidence not in ("low", "medium", "high"):
            raise IntentRejected("confidence must be low, medium or high")
        if not candidate.rationale or len(candidate.rationale) > 1000:
            raise IntentRejected("rationale is required and must be at most 1000 characters")
        if CONTROL.search(candidate.rationale):
            raise IntentRejected("rationale contains control characters")
        warnings: list[str] = []
        if spec.risk in ("intrusive", "destructive"):
            warnings.append("this action is intrusive and always requires explicit approval")
        return ValidatedIntent(candidate, target, payload, spec.risk, candidate.phase or spec.phase,
                               self.approval_required(spec, mode), warnings)

    # -- policy --------------------------------------------------------------
    def approval_required(self, spec: IntentTypeSpec, mode: str) -> bool:
        if spec.risk == "destructive":
            return True  # never automatic, ever
        if spec.risk == "intrusive":
            # Hands-free: intrusive may auto-run only when the operator explicitly opts in AND the
            # sandbox (blast-radius isolation) is enabled; otherwise the intrusive hard floor holds.
            if not (self.config.allow_intrusive_auto and self.config.sandbox.enabled):
                return True
        if mode == "assisted":
            return self.config.approval_assisted == "all"
        if mode == "semi_auto":
            return spec.risk in self.config.approval_semi_auto_risks
        if mode == "auto":
            return spec.risk in self.config.approval_auto_risks
        raise IntentRejected(f"unknown mode {mode!r}")

    # -- targets -------------------------------------------------------------
    def _target(self, intent_type: str, raw: str) -> str:
        if not raw or len(raw) > 2048 or CONTROL.search(raw):
            raise IntentRejected("target is empty, too long or contains control characters")
        if intent_type in ("http_probe", "content_discovery", "vuln_scan", "sqli_test", "sqli_dump",
                           "cmd_injection_test", "xss_test", "ssti_test", "lfi_test", "ssrf_test",
                           "nosqli_test", "xxe_test", "upload_test", "jwt_test", "deserialization_test",
                           "idor_test", "rce_command", "post_recon", "local_privesc_check",
                           "authenticated_scan", "web_login", "mattermost_harvest"):
            return self._url(raw)
        if intent_type in ("exploit_check", "exploit_run", "credential_validation", "lateral_exec",
                           "kerberoast", "pass_the_hash", "dcsync", "gmsa_read", "laps_read",
                           "adcs_enrol",
                           "reverse_shell", "post_session", "local_exploit", "custom_command", "custom_poc",
                           "port_scan", "ftp_enum", "smb_enum", "snmp_enum", "service_enum",
                           "vhost_discovery", "bruteforce", "mimikatz_dump", "windows_privesc_check",
                           "hash_crack", "ssh_privesc_check", "ad_recon", *NSE_ENUM_TYPES):
            return self._hostport(raw)
        raise IntentRejected(f"no target validator for {intent_type}")

    def _url(self, raw: str) -> str:
        parsed = urlparse(raw.strip())
        if parsed.scheme.lower() not in ("http", "https"):
            raise IntentRejected("only http and https URLs are allowed")
        if parsed.username or parsed.password:
            raise IntentRejected("URLs must not contain credentials")
        host = parsed.hostname
        if not host:
            raise IntentRejected("URL has no host")
        self._host(host)
        try:
            port = parsed.port
        except ValueError as exc:
            raise IntentRejected(f"invalid URL port: {exc}") from None
        if port is not None and not (1 <= port <= 65535):
            raise IntentRejected("URL port must be 1-65535")
        decoded_path = unquote(parsed.path or "/")
        if ".." in decoded_path.split("/") or "\x00" in decoded_path:
            raise IntentRejected("URL path traversal is not allowed")
        if not is_safe_path(parsed.path or "/"):
            raise IntentRejected("URL path contains characters this subsystem does not send")
        query = parsed.query
        if len(query) > 2048 or any(c in query for c in "\r\n\x00"):
            raise IntentRejected("URL query is too long or contains control characters")
        for key, _ in parse_qsl(query, keep_blank_values=True):
            if not key or len(key) > 128:
                raise IntentRejected("URL query parameter names must be 1-128 characters")
        netloc = host.lower()
        if ":" in netloc and not netloc.startswith("["):
            netloc = f"[{netloc}]"
        if port is not None:
            netloc = f"{netloc}:{port}"
        return urlunparse((parsed.scheme.lower(), netloc, parsed.path or "/", "", query, ""))

    def _hostport(self, raw: str) -> str:
        value = raw.strip()
        if value.startswith("["):
            end = value.find("]")
            if end < 0:
                raise IntentRejected("invalid IPv6 target")
            host, rest = value[1:end], value[end + 1:]
            if rest and not rest.startswith(":"):
                raise IntentRejected("invalid host:port")
            port = rest[1:] if rest else ""
        elif value.count(":") == 1:
            host, port = value.rsplit(":", 1)
        else:
            host, port = value, ""
        self._host(host)
        if port:
            if not port.isdigit() or not (1 <= int(port) <= 65535):
                raise IntentRejected("invalid target port")
            port = str(int(port))
        result = host.lower()
        if ":" in result and not result.startswith("["):
            result = f"[{result}]"
        return f"{result}:{port}" if port else result

    def _host(self, host: str) -> None:
        if not host or len(host) > 253 or CONTROL.search(host):
            raise IntentRejected("invalid host")
        if host.lower() in BLOCKED_METADATA_HOSTS:
            raise IntentRejected("cloud metadata endpoints are never valid targets in this subsystem")
        try:
            ip_address(host)
            return
        except ValueError:
            pass
        if not is_safe_host(host) or ".." in host or host.startswith("-"):
            raise IntentRejected(f"invalid host name {host!r}")

    def _check_scope(self, target: str, intent_type: str) -> None:
        check = urlparse(target).hostname if intent_type in ("http_probe", "content_discovery", "vuln_scan", "sqli_test", "sqli_dump",
                                                             "cmd_injection_test", "xss_test", "ssti_test", "lfi_test",
                                                             "ssrf_test", "nosqli_test", "xxe_test", "upload_test",
                                                             "jwt_test", "deserialization_test", "idor_test", "rce_command",
                                                             "post_recon", "local_privesc_check", "authenticated_scan", "web_login",
                                                             "mattermost_harvest") else target
        if check is None:
            raise IntentRejected("could not determine target host")
        if ":" in check and not check.startswith("["):
            # hostport() formats IPv6 with brackets; urlparse returns it without them.
            pass
        if not self.is_in_scope(check):
            raise IntentRejected(f"target {check!r} is not in the engagement scope")

    def _check_refs(self, candidate: IntentCandidate) -> None:
        for ref in candidate.anchors:
            if not self.exists_asset(ref):
                raise IntentRejected(f"anchor {ref!r} does not reference a known asset")
        if len(candidate.requires) > 10:
            raise IntentRejected("an intent may depend on at most 10 intents")

    # -- payload validation --------------------------------------------------
    def _payload(self, intent_type: str, payload: dict[str, Any], target: str) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise IntentRejected("payload must be an object")
        if intent_type == "http_probe":
            self._keys(payload, set())
            return {}
        if intent_type == "content_discovery":
            self._keys(payload, set())
            return {}
        if intent_type in ("port_scan", "ftp_enum", "smb_enum", "snmp_enum"):
            self._keys(payload, set())
            return {}
        if intent_type in NSE_ENUM_TYPES:
            self._keys(payload, set())
            return {}
        if intent_type == "service_enum":
            self._keys(payload, {"ports"})
            ports = payload.get("ports", [])
            if not isinstance(ports, list) or not ports:
                raise IntentRejected("service_enum ports must be a non-empty list")
            if not all(isinstance(p, int) and 1 <= p <= 65535 for p in ports):
                raise IntentRejected("service_enum ports must be integers 1-65535")
            return {"ports": [int(p) for p in ports]}
        if intent_type == "bruteforce":
            self._keys(payload, {"protocol", "username", "wordlist"})
            protocol = str(payload.get("protocol", "")).lower()
            if protocol not in ("ftp", "ssh", "smb", "mysql"):
                raise IntentRejected("bruteforce protocol must be ftp, ssh, smb or mysql")
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("bruteforce username is invalid")
            wordlist = payload.get("wordlist")
            if not isinstance(wordlist, str) or not wordlist.strip():
                raise IntentRejected("bruteforce wordlist must be a file path")
            return {"protocol": protocol, "username": username, "wordlist": wordlist.strip()}
        if intent_type == "authenticated_scan":
            self._keys(payload, {"protocol", "username", "password"})
            protocol = str(payload.get("protocol", "http")).lower()
            if protocol != "http":
                raise IntentRejected("authenticated_scan protocol must be http")
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("authenticated_scan username is invalid")
            password = payload.get("password")
            if not isinstance(password, str) or not password or CONTROL.search(password):
                raise IntentRejected("authenticated_scan password is invalid")
            return {"protocol": "http", "username": username, "password": password}
        if intent_type == "web_login":
            self._keys(payload, {"username", "password"})
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("web_login username is invalid")
            password = payload.get("password")
            if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
                raise IntentRejected("web_login password must be 1-256 characters without control characters")
            return {"username": username, "password": password}
        if intent_type == "vuln_scan":
            self._keys(payload, {"severities"})
            severities = payload.get("severities", list(self.config.nuclei_severities))
            if not isinstance(severities, list) or not severities:
                raise IntentRejected("vuln_scan severities must be a non-empty list")
            bad = set(severities) - {"critical", "high", "medium", "low", "info", "unknown"}
            if bad:
                raise IntentRejected(f"invalid nuclei severity: {', '.join(sorted(bad))}")
            return {"severities": severities}
        if intent_type == "sqli_test":
            self._keys(payload, {"parameter", "technique", "data"})
            param = payload.get("parameter")
            if param is not None and (not isinstance(param, str) or not re.fullmatch(r"[A-Za-z0-9_.\[\]-]{1,128}", param)):
                raise IntentRejected("sqli_test parameter is invalid")
            technique = str(payload.get("technique") or self.config.sqli.technique).upper()
            if not technique or not re.fullmatch(r"[BEUSTQ]+", technique):
                raise IntentRejected("sqli_test technique must be a combination of B, E, U, S, T, Q")
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("sqli_test data must be a short, control-free form string")
                if not re.fullmatch(r"[A-Za-z0-9_.%+&=;\[\]\-]{0,2048}", data):
                    raise IntentRejected("sqli_test data contains unsupported characters")
            if not urlparse(target).query and not data:
                raise IntentRejected("sqli_test needs a URL with a query string or an explicit form body")
            return {"parameter": param, "technique": technique, **({"data": data} if data else {})}
        if intent_type == "sqli_dump":
            self._keys(payload, {"data", "technique", "table", "limit"})
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("sqli_dump data must be a short, control-free form string")
                if not re.fullmatch(r"[A-Za-z0-9_.%+&=;\[\]\-]{0,2048}", data):
                    raise IntentRejected("sqli_dump data contains unsupported characters")
            technique = str(payload.get("technique") or self.config.sqli.technique).upper()
            if not technique or not re.fullmatch(r"[BEUSTQ]+", technique):
                raise IntentRejected("sqli_dump technique must be a combination of B, E, U, S, T, Q")
            table = str(payload.get("table", "")).strip()
            if not table or not re.fullmatch(r"[A-Za-z0-9_.]{1,64}", table):
                raise IntentRejected("sqli_dump table must be a plain table name")
            limit = payload.get("limit", 20)
            if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 100):
                raise IntentRejected("sqli_dump limit must be an integer 1-100")
            if not urlparse(target).query and not data:
                raise IntentRejected("sqli_dump needs a URL with a query string or an explicit form body")
            return {"data": data, "technique": technique, "table": table, "limit": int(limit)}
        if intent_type == "cmd_injection_test":
            self._keys(payload, {"data"})
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("cmd_injection_test data must be a short, control-free form string")
                if not re.fullmatch(r"[A-Za-z0-9_.%+&=;\[\]\-]{0,2048}", data):
                    raise IntentRejected("cmd_injection_test data contains unsupported characters")
            return {"data": data} if data else {}
        if intent_type == "xss_test":
            self._keys(payload, {"data"})
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("xss_test data must be a short, control-free form string")
                if not re.fullmatch(r"[A-Za-z0-9_.%+&=;\[\]\-]{0,2048}", data):
                    raise IntentRejected("xss_test data contains unsupported characters")
            return {"data": data} if data else {}
        if intent_type == "ssti_test":
            self._keys(payload, {"data"})
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("ssti_test data must be a short, control-free form string")
                if not re.fullmatch(r"[A-Za-z0-9_.%+&=;\[\]\-]{0,2048}", data):
                    raise IntentRejected("ssti_test data contains unsupported characters")
            return {"data": data} if data else {}
        if intent_type == "lfi_test":
            self._keys(payload, {"payload"})
            return self._injection_override("lfi_test", payload.get("payload"))
        if intent_type == "ssrf_test":
            self._keys(payload, set())
            return {}
        if intent_type == "xxe_test":
            self._keys(payload, set())
            return {}
        if intent_type == "jwt_test":
            self._keys(payload, {"token", "cookie_name"})
            token = payload.get("token")
            if token is not None:
                if not isinstance(token, str) or not (1 <= len(token) <= 4096) or CONTROL.search(token):
                    raise IntentRejected("jwt_test token must be a compact JWT string without control characters")
                if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*", token):
                    raise IntentRejected("jwt_test token must be a compact JWT (header.payload.signature)")
            cookie_name = payload.get("cookie_name")
            if cookie_name is not None:
                if not isinstance(cookie_name, str) or not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}", cookie_name):
                    raise IntentRejected("jwt_test cookie_name is invalid")
            clean = {}
            if token is not None:
                clean["token"] = token
            if cookie_name is not None:
                clean["cookie_name"] = cookie_name
            return clean
        if intent_type == "deserialization_test":
            self._keys(payload, {"data", "content_type"})
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("deserialization_test data must be a short, control-free string")
                if not re.fullmatch(r"[ -~]{0,2048}", data):
                    raise IntentRejected("deserialization_test data contains unsupported characters")
            content_type = str(payload.get("content_type", "json")).lower()
            if content_type not in ("json", "xml", "form"):
                raise IntentRejected("deserialization_test content_type must be json, xml or form")
            return {**( {"data": data} if data else {}), "content_type": content_type}
        if intent_type == "idor_test":
            self._keys(payload, {"parameter"})
            param = payload.get("parameter")
            if param is not None and (not isinstance(param, str) or not re.fullmatch(r"[A-Za-z0-9_.\[\]-]{1,128}", param)):
                raise IntentRejected("idor_test parameter is invalid")
            if not urlparse(target).query:
                raise IntentRejected("idor_test needs a URL with a query string")
            return {**( {"parameter": param} if param else {})}
        if intent_type == "nosqli_test":
            self._keys(payload, {"data", "method", "payload"})
            data = payload.get("data")
            if data is not None:
                if not isinstance(data, str) or len(data) > 2048 or CONTROL.search(data):
                    raise IntentRejected("nosqli_test data must be a short, control-free form string")
                if not re.fullmatch(r"[A-Za-z0-9_.%+&=;\[\]\-]{0,2048}", data):
                    raise IntentRejected("nosqli_test data contains unsupported characters")
            method = str(payload.get("method", "POST")).upper()
            if method not in ("GET", "POST"):
                raise IntentRejected("nosqli_test method must be GET or POST")
            override = self._injection_override("nosqli_test", payload.get("payload"))
            return {**({"data": data} if data else {}), "method": method, **override}
        if intent_type == "upload_test":
            self._keys(payload, {"field", "filename"})
            field = str(payload.get("field") or "file")
            if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}", field):
                raise IntentRejected("upload_test field is invalid")
            filename = str(payload.get("filename") or "aiszx_test.php")
            if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}\.php", filename):
                raise IntentRejected("upload_test filename must be a .php name")
            return {"field": field, "filename": filename}
        if intent_type == "vhost_discovery":
            self._keys(payload, {"domain"})
            domain = payload.get("domain")
            if not isinstance(domain, str) or not domain.strip():
                raise IntentRejected("vhost_discovery domain must be a non-empty string")
            domain = domain.strip().strip(".")
            if not is_safe_host(domain):
                raise IntentRejected("vhost_discovery domain is invalid")
            return {"domain": domain}
        if intent_type in ("exploit_check", "exploit_run"):
            allowed = {"module", "cve", "options"} | ({"payload", "command", "lhost", "lport"} if intent_type == "exploit_run" else set())
            self._keys(payload, allowed)
            module = payload.get("module")
            cve = payload.get("cve")
            if module is None:
                if intent_type == "exploit_run" or cve is None:
                    raise IntentRejected(SAFE_MODULES)
            else:
                if not isinstance(module, str) or module not in set(self.config.exploit_modules.values()):
                    raise IntentRejected(SAFE_MODULES)
            if cve is not None:
                if not isinstance(cve, str) or not re.fullmatch(r"CVE-\d{4}-\d{4,7}", cve.upper()):
                    raise IntentRejected("exploit_check cve must look like CVE-2024-25641")
                cve = cve.upper()
            options = payload.get("options") or {}
            if not isinstance(options, dict) or len(options) > 20:
                raise IntentRejected("msf options must be an object with at most 20 entries")
            clean_options = {}
            for key, value in options.items():
                if not isinstance(key, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", key):
                    raise IntentRejected("msf option names must be uppercase identifiers")
                if key not in ALLOWED_MSF_OPTIONS:
                    raise IntentRejected(f"msf option {key} is not allowed")
                if not isinstance(value, (str, int, bool)):
                    raise IntentRejected(f"msf option {key} must be a scalar")
                text = str(value)
                if not SAFE_VALUE.fullmatch(text) or CONTROL.search(text):
                    raise IntentRejected(f"msf option {key} contains unsupported characters")
                clean_options[key] = text
            if intent_type == "exploit_check":
                result = {"options": clean_options}
                if module is not None:
                    result["module"] = module
                if cve is not None:
                    result["cve"] = cve
                return result
            payload_name = payload.get("payload", "cmd/unix/generic")
            if payload_name not in ALLOWED_MSF_PAYLOADS:
                raise IntentRejected(f"payload must be one of {', '.join(sorted(ALLOWED_MSF_PAYLOADS))}")
            command = payload.get("command")
            if not isinstance(command, str) or not re.fullmatch(r"(id|whoami|hostname|pwd|ipconfig|systeminfo)", command):
                raise IntentRejected("exploit_run command must be one of id, whoami, hostname, pwd, ipconfig, systeminfo")
            clean_options["PAYLOAD"] = payload_name
            clean_options["CMD"] = command
            if payload.get("lhost") is not None:
                lhost = str(payload["lhost"])
                if not is_safe_host(lhost):
                    raise IntentRejected("invalid LHOST")
                clean_options["LHOST"] = lhost
            if payload.get("lport") is not None:
                if not str(payload["lport"]).isdigit() or not (1 <= int(payload["lport"]) <= 65535):
                    raise IntentRejected("invalid LPORT")
                clean_options["LPORT"] = str(payload["lport"])
            return {"module": module, "options": clean_options, "payload": payload_name, "command": command}
        if intent_type in ("credential_validation", "lateral_exec"):
            allowed = {"protocol", "username", "password", "domain"} | ({"command"} if intent_type == "lateral_exec" else set())
            self._keys(payload, allowed)
            protocol = str(payload.get("protocol", "smb")).lower()
            if protocol not in ALLOWED_PROTOCOLS:
                raise IntentRejected(f"protocol must be one of {', '.join(ALLOWED_PROTOCOLS)}")
            username = payload.get("username")
            password = payload.get("password")
            domain = payload.get("domain", "")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("username is invalid")
            if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
                raise IntentRejected("password must be 1-256 characters without control characters")
            if domain and (not isinstance(domain, str) or not SAFE_USER.fullmatch(str(domain))):
                raise IntentRejected("domain is invalid")
            clean = {"protocol": protocol, "username": username, "password": password,
                     **({"domain": str(domain)} if domain else {})}
            if intent_type == "lateral_exec":
                command = payload.get("command")
                if command not in LATERAL_COMMANDS:
                    raise IntentRejected(f"lateral command must be one of {', '.join(sorted(LATERAL_COMMANDS))}")
                clean["command"] = command
            return clean
        if intent_type == "mimikatz_dump":
            self._keys(payload, {"username", "password", "domain"})
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("mimikatz_dump username is invalid")
            password = payload.get("password")
            if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
                raise IntentRejected("mimikatz_dump password must be 1-256 characters without control characters")
            domain = payload.get("domain", "")
            if domain and (not isinstance(domain, str) or not SAFE_USER.fullmatch(str(domain))):
                raise IntentRejected("mimikatz_dump domain is invalid")
            return {"username": username, "password": password, **( {"domain": str(domain)} if domain else {})}
        if intent_type == "windows_privesc_check":
            self._keys(payload, {"username", "password", "domain"})
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("windows_privesc_check username is invalid")
            password = payload.get("password")
            if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
                raise IntentRejected("windows_privesc_check password must be 1-256 characters without control characters")
            domain = payload.get("domain", "")
            if domain and (not isinstance(domain, str) or not SAFE_USER.fullmatch(str(domain))):
                raise IntentRejected("windows_privesc_check domain is invalid")
            return {"username": username, "password": password, **( {"domain": str(domain)} if domain else {})}
        if intent_type == "hash_crack":
            self._keys(payload, {"hash", "type", "username"})
            h = payload.get("hash")
            if not isinstance(h, str):
                raise IntentRejected("hash_crack hash must be a string")
            htype = str(payload.get("type", "md5")).lower()
            if htype == "bcrypt":
                if not re.fullmatch(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}", h):
                    raise IntentRejected("hash_crack bcrypt hash must be a valid $2a/$2b/$2y string")
            else:
                h = h.strip().lower()
                if not re.fullmatch(r"[a-f0-9]{32,64}(:[a-f0-9]{32})?", h):
                    raise IntentRejected("hash_crack hash must be a 32-64 char hex string (or LM:NT)")
            if htype not in ("md5", "sha1", "ntlm", "nt", "bcrypt"):
                raise IntentRejected("hash_crack type must be md5, sha1, ntlm or bcrypt")
            username = payload.get("username") or ""
            if username and (not isinstance(username, str) or not SAFE_USER.fullmatch(str(username))):
                raise IntentRejected("hash_crack username is invalid")
            return {"hash": h, "type": htype, "username": username}
        if intent_type == "ssh_privesc_check":
            self._keys(payload, {"username", "password"})
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("ssh_privesc_check username is invalid")
            password = payload.get("password")
            if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
                raise IntentRejected("ssh_privesc_check password must be 1-256 characters without control characters")
            return {"username": username, "password": password}
        if intent_type == "mattermost_harvest":
            self._keys(payload, {"username", "password"})
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("mattermost_harvest username is invalid")
            password = payload.get("password")
            if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
                raise IntentRejected("mattermost_harvest password must be 1-256 characters without control characters")
            return {"username": username, "password": password}
        if intent_type == "kerberoast":
            self._keys(payload, {"domain", "username", "password"})
            return self._domain_creds(payload)
        if intent_type == "ad_recon":
            self._keys(payload, {"domain", "username", "password"})
            return self._domain_creds(payload)
        if intent_type == "pass_the_hash":
            self._keys(payload, {"protocol", "username", "hash", "domain", "command"})
            protocol = str(payload.get("protocol", "smb")).lower()
            if protocol not in ("smb", "winrm"):
                raise IntentRejected("pass_the_hash protocol must be smb or winrm")
            username = payload.get("username")
            if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
                raise IntentRejected("username is invalid")
            hash_value = payload.get("hash")
            if not isinstance(hash_value, str) or not re.fullmatch(r"[A-Fa-f0-9]{32}(:[A-Fa-f0-9]{32})?", hash_value):
                raise IntentRejected("hash must be an NTLM hash (LM:NT or NT only)")
            domain = payload.get("domain", "")
            if domain and (not isinstance(domain, str) or not SAFE_USER.fullmatch(str(domain))):
                raise IntentRejected("domain is invalid")
            command = payload.get("command", "whoami")
            if command not in LATERAL_COMMANDS:
                raise IntentRejected(f"pass_the_hash command must be one of {', '.join(sorted(LATERAL_COMMANDS))}")
            return {"protocol": protocol, "username": username, "hash": hash_value,
                    **( {"domain": str(domain)} if domain else {}), "command": command}
        if intent_type == "dcsync":
            self._keys(payload, {"domain", "username", "password"})
            return self._domain_creds(payload)
        if intent_type in ("gmsa_read", "laps_read"):
            self._keys(payload, {"domain", "username", "password", "account"})
            creds = self._domain_creds(payload)
            account = payload.get("account")
            if account is not None:
                if not isinstance(account, str) or not re.fullmatch(r"[A-Za-z0-9._@\\$-]{1,128}", account):
                    raise IntentRejected(f"{intent_type} account is invalid")
                creds["account"] = account
            return creds
        if intent_type == "adcs_enrol":
            self._keys(payload, {"domain", "username", "password", "ca", "template", "upn"})
            creds = self._domain_creds(payload)
            ca = payload.get("ca")
            if not isinstance(ca, str) or not (1 <= len(ca) <= 256) or CONTROL.search(ca):
                raise IntentRejected("adcs_enrol ca is invalid")
            template = payload.get("template")
            if not isinstance(template, str) or not (1 <= len(template) <= 256) or CONTROL.search(template):
                raise IntentRejected("adcs_enrol template is invalid")
            upn = payload.get("upn")
            if not isinstance(upn, str) or not (1 <= len(upn) <= 256) or CONTROL.search(upn) \
                    or not re.fullmatch(r"[A-Za-z0-9._@\\-]{1,256}", upn):
                raise IntentRejected("adcs_enrol upn is invalid")
            creds.update({"ca": ca, "template": template, "upn": upn})
            return creds
        if intent_type == "rce_command":
            self._keys(payload, {"vector", "command"})
            vector = payload.get("vector")
            if vector not in ("sqlmap", "commix", "webshell"):
                raise IntentRejected("rce_command vector must be sqlmap, commix or webshell")
            command = payload.get("command", "id")
            if command not in LATERAL_COMMANDS:
                raise IntentRejected(f"rce_command command must be one of {', '.join(sorted(LATERAL_COMMANDS))}")
            return {"vector": vector, "command": command}
        if intent_type in ("post_recon", "local_privesc_check"):
            self._keys(payload, {"vector"})
            vector = payload.get("vector")
            if vector not in ("sqlmap", "commix", "webshell"):
                raise IntentRejected(f"{intent_type} vector must be sqlmap, commix or webshell")
            return {"vector": vector}
        if intent_type == "reverse_shell":
            self._keys(payload, {"payload", "lhost", "lport"})
            payload_name = payload.get("payload", "linux/x64/meterpreter/reverse_tcp")
            if not isinstance(payload_name, str) or not re.fullmatch(r"[\w/]+/reverse_tcp", payload_name):
                raise IntentRejected("reverse_shell payload must be a reverse_tcp payload path")
            lhost = str(payload.get("lhost", ""))
            if not lhost or not is_safe_host(lhost):
                raise IntentRejected("invalid LHOST")
            lport = payload.get("lport")
            if not str(lport).isdigit() or not (1 <= int(lport) <= 65535):
                raise IntentRejected("invalid LPORT")
            return {"payload": payload_name, "lhost": lhost, "lport": str(lport)}
        if intent_type == "post_session":
            self._keys(payload, {"module", "session"})
            module = payload.get("module")
            if not isinstance(module, str) or not re.fullmatch(r"post/(linux|windows|multi)/(gather|recon)/[\w/]+", module):
                raise IntentRejected("post_session module must be a gather/recon post module")
            session = str(payload.get("session", ""))
            if not session or not session.isdigit():
                raise IntentRejected("post_session session must be a session id")
            return {"module": module, "session": session}
        if intent_type == "local_exploit":
            self._keys(payload, {"module", "session", "lhost", "lport"})
            module = payload.get("module")
            if not isinstance(module, str) or not re.fullmatch(r"exploit/(linux|windows|multi)/local/[\w/]+", module):
                raise IntentRejected("local_exploit module must be a local exploit module")
            session = str(payload.get("session", ""))
            if not session or not session.isdigit():
                raise IntentRejected("local_exploit session must be a session id")
            lhost = str(payload.get("lhost", ""))
            if not lhost or not is_safe_host(lhost):
                raise IntentRejected("invalid LHOST")
            lport = payload.get("lport")
            if not str(lport).isdigit() or not (1 <= int(lport) <= 65535):
                raise IntentRejected("invalid LPORT")
            return {"module": module, "session": session, "lhost": lhost, "lport": str(lport)}
        if intent_type in ("custom_command", "custom_poc"):
            self._keys(payload, {"argv", "explanation"})
            argv = payload.get("argv")
            if not isinstance(argv, list) or not (1 <= len(argv) <= 20):
                raise IntentRejected(f"{intent_type} argv must be a list of 1-20 tokens")
            clean_argv = []
            for token in argv:
                if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_./@:=+%-]{1,128}", token):
                    raise IntentRejected(
                        f"{intent_type} argv token is invalid (no spaces, quotes or shell metacharacters)")
                clean_argv.append(token)
            explanation = payload.get("explanation", "")
            if not isinstance(explanation, str) or len(explanation) > 1000 or CONTROL.search(explanation):
                raise IntentRejected(f"{intent_type} explanation must be at most 1000 control-free characters")
            return {"argv": clean_argv, "explanation": explanation}
        raise IntentRejected(f"no payload validator for {intent_type}")

    @staticmethod
    def _domain_creds(payload: dict[str, Any]) -> dict[str, Any]:
        domain = payload.get("domain")
        username = payload.get("username")
        password = payload.get("password")
        if not isinstance(domain, str) or not SAFE_USER.fullmatch(domain):
            raise IntentRejected("domain is invalid")
        if not isinstance(username, str) or not SAFE_USER.fullmatch(username):
            raise IntentRejected("username is invalid")
        if not isinstance(password, str) or not (1 <= len(password) <= 256) or CONTROL.search(password):
            raise IntentRejected("password must be 1-256 characters without control characters")
        return {"domain": domain, "username": username, "password": password}

    @staticmethod
    def _keys(payload: dict[str, Any], allowed: set[str]) -> None:
        unknown = set(payload) - allowed
        if unknown:
            raise IntentRejected(f"unsupported payload key(s): {', '.join(sorted(unknown))}")

    @staticmethod
    def _injection_override(intent_type: str, value: Any) -> dict[str, str]:
        """Validate an optional analyst/LLM-proposed injection string (tried before registry payloads)."""
        if value is None:
            return {}
        if not isinstance(value, str) or not (1 <= len(value) <= 512) or CONTROL.search(value):
            raise IntentRejected(f"{intent_type} payload must be 1-512 characters without control characters")
        if not re.fullmatch(r"[!-~ ]{1,512}", value):
            raise IntentRejected(f"{intent_type} payload contains unsupported characters")
        return {"payload": value}


def risk_allowed_by_ceiling(risk: str, ceiling: str) -> bool:
    return RISK_ORDER.index(risk) <= RISK_ORDER.index(ceiling)


def normalize_risk_ceiling(value: str) -> str:
    value = value.strip().lower().replace("-", "_")
    if value not in RISK_ORDER:
        raise ValidationError(f"risk ceiling must be one of {', '.join(RISK_ORDER)}")
    return value
