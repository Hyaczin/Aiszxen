"""Deterministic goal-driven planning: turn the current graph state into a small set of next intents.

The planner is deliberately boring. It never guesses credentials, never invents targets, and never
proposes an action whose preconditions are absent from the graph. The optional LLM planner (llm.py)
may add suggestions, but they pass through exactly the same validator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import parse_qsl, urlparse

from aiszx.core.config import OffensiveConfig
from aiszx.offensive.models import INTENT_FAILED, Asset, IntentCandidate, Task, reverify_ref
from aiszx.offensive.store import OffensiveStore


@dataclass
class Plan:
    candidates: list[IntentCandidate]
    notes: list[str]


_SERVICE_INTENT = {
    21: "ftp_enum", 445: "smb_enum", 139: "smb_enum", 161: "snmp_enum",
    22: "ssh_enum", 389: "ldap_enum", 636: "ldap_enum", 3306: "mysql_enum",
    2049: "nfs_enum", 6379: "redis_enum", 27017: "mongodb_enum", 27018: "mongodb_enum",
    25: "smtp_enum", 1433: "mssql_enum", 3389: "rdp_enum", 111: "rpc_enum",
}
_SERVICE_INTENT_BY_NAME = {
    "ftp": "ftp_enum", "smb": "smb_enum", "microsoft-ds": "smb_enum", "netbios-ssn": "smb_enum",
    "samba": "smb_enum", "snmp": "snmp_enum", "ssh": "ssh_enum", "ldap": "ldap_enum",
    "ldaps": "ldap_enum", "mysql": "mysql_enum", "mariadb": "mysql_enum", "nfs": "nfs_enum",
    "redis": "redis_enum", "mongodb": "mongodb_enum", "mongod": "mongodb_enum",
    "smtp": "smtp_enum", "mssql": "mssql_enum", "ms-sql-s": "mssql_enum", "ms-sql-m": "mssql_enum",
    "rdp": "rdp_enum", "ms-wbt-server": "rdp_enum", "rpcbind": "rpc_enum", "sunrpc": "rpc_enum",
}

# Injection intents applicable to a GET query string vs a submitted form body (the NoSQLi adapter
# needs an explicit form body, and LFI/SSRF/IDOR operate on the query string).
_QUERY_INTENTS = ("sqli_test", "cmd_injection_test", "xss_test", "lfi_test", "ssrf_test", "idor_test")
_FORM_INTENTS = ("sqli_test", "cmd_injection_test", "xss_test", "nosqli_test")

# Parameter-name tokens -> the injection intents worth trying when a query/field name suggests that
# sink class. Routing by name keeps the matrix bounded (instead of firing every class at every input);
# unknown names fall back to a minimal default in ``Planner._injection_intents``.
_PARAM_HINTS: tuple[tuple[str, str], ...] = (
    ("id", "sqli_test"), ("id", "idor_test"),
    ("uid", "idor_test"), ("uid", "sqli_test"),
    ("user", "idor_test"), ("user", "sqli_test"), ("user", "nosqli_test"),
    ("account", "idor_test"), ("account", "sqli_test"),
    ("order", "idor_test"), ("invoice", "idor_test"), ("ref", "idor_test"), ("object", "idor_test"),
    ("file", "lfi_test"), ("page", "lfi_test"), ("path", "lfi_test"), ("include", "lfi_test"),
    ("q", "xss_test"), ("q", "sqli_test"), ("search", "xss_test"), ("search", "sqli_test"),
    ("query", "xss_test"), ("query", "sqli_test"),
    ("name", "xss_test"), ("comment", "xss_test"), ("message", "xss_test"),
    ("url", "ssrf_test"), ("redirect", "ssrf_test"), ("next", "ssrf_test"),
    ("ip", "cmd_injection_test"), ("cmd", "cmd_injection_test"), ("exec", "cmd_injection_test"),
    ("host", "cmd_injection_test"), ("target", "cmd_injection_test"),
)


class Planner:
    def __init__(self, config: OffensiveConfig, *, wordlist: str | None = None) -> None:
        self.config = config
        self.wordlist = wordlist
        from aiszx.offensive.llm import LlmProposer

        self._llm = LlmProposer(config.llm, allowed_intent_types=config.allowed_intent_types)

    def plan(self, task: Task, store: OffensiveStore) -> Plan:
        if task.stop_requested:
            return Plan([], ["stop requested"])
        assets = store.assets(task.id)
        by_kind: dict[str, list[Asset]] = {}
        for asset in assets:
            by_kind.setdefault(asset.kind, []).append(asset)
        phase = task.phase
        notes: list[str] = []
        if phase == "recon":
            candidates = self._recon(task, by_kind, notes)
        elif phase == "enum":
            candidates = self._enum(task, by_kind, notes)
        elif phase == "attack":
            candidates = self._attack(task, by_kind, notes)
        elif phase == "post":
            candidates = self._post(task, by_kind, notes)
        elif phase == "validation":
            candidates = self.reverify(task, store).candidates
        else:
            candidates = []
        candidates += self._authenticated(task, by_kind, store)
        if task.objective == "web":
            candidates = [c for c in candidates if c.type in
                          ("port_scan", "http_probe", "content_discovery", "vuln_scan", "sqli_test", "sqli_dump",
                           "cmd_injection_test", "xss_test", "ssti_test", "lfi_test", "ssrf_test",
                           "nosqli_test", "jwt_test", "deserialization_test", "idor_test", "vhost_discovery",
                           "upload_test",
                           "hash_crack", "mattermost_harvest", "exploit_check", "rce_command",
                           "post_recon", "local_privesc_check", "reverse_shell", "post_session",
                           "local_exploit", "authenticated_scan", "web_login")]
        if self._llm.enabled:
            try:
                from aiszx.offensive.context import summarize

                context = summarize(task, assets, store.intents(task.id), store.findings(task.id))
                candidates.extend(self._llm.propose(task, context, phase))
            except Exception as exc:  # an LLM outage must never block deterministic planning
                notes.append(f"LLM proposer skipped this cycle: {exc}")
        return Plan(candidates, notes)

    def reflect(self, task: Task, store) -> Plan:
        """Self-correction: ask the LLM for alternatives after failed intents.

        The runner calls this after a drain cycle that produced failures. It re-feeds the graph —
        including the failed intents and their errors — so the model can propose different next
        steps instead of repeating what failed. The deterministic planner remains the floor; this
        only *adds* bounded candidates that still pass the downstream validator/scope/approval gate.
        """
        if not self._llm.enabled:
            return Plan([], [])
        failures = store.intents(task.id, state=INTENT_FAILED)
        if not failures:
            return Plan([], [])
        from aiszx.offensive.context import summarize

        context = ("REFLECTION: the intents below failed. Propose different next steps that avoid "
                   "repeating them; only propose actions whose preconditions are already observed.\n"
                   + summarize(task, store.assets(task.id), store.intents(task.id), store.findings(task.id)))
        try:
            candidates = self._llm.propose(task, context, task.phase)
        except Exception as exc:  # an LLM outage must never block self-correction
            return Plan([], [f"LLM reflection skipped: {exc}"])
        return Plan(candidates, [])

    def explore(self, task: Task, store) -> Plan:
        """Novel exploration: a last-chance LLM pass when the deterministic plan is exhausted.

        Fires when the deterministic planner has nothing further for the phase. The model may
        propose any in-catalogue intent or a sandboxed ``custom_command``/``custom_poc`` to keep
        advancing the goal. Deterministic candidates always run first; this only adds bounded,
        validated proposals.
        """
        if not self._llm.enabled:
            return Plan([], [])
        from aiszx.offensive.context import summarize

        context = ("EXPLORE: the deterministic planner has no further steps for this phase. Propose "
                   "one or two novel next actions to advance toward the goal; a sandboxed "
                   "custom_command/custom_poc is allowed. Only propose actions whose preconditions "
                   "are already observed.\n"
                   + summarize(task, store.assets(task.id), store.intents(task.id), store.findings(task.id)))
        try:
            candidates = self._llm.propose(task, context, task.phase)
        except Exception as exc:  # an LLM outage must never block the loop
            return Plan([], [f"LLM exploration skipped: {exc}"])
        return Plan(candidates, [])

    def reverify(self, task: Task, store) -> Plan:
        """Re-propose re-runnable open-proof-gap findings for an independent re-verification run.

        Runs in the ``validation`` phase. Each candidate re-runs the finding's producing intent (a
        clean, independent check) and carries ``source_ref=reverify:<finding id>`` so it gets its
        own fingerprint and row instead of deduping against the original action.
        """
        candidates = []
        for finding in store.reverifiable_findings(task.id):
            candidates.append(IntentCandidate(
                type=finding["type"], target=finding["target"], payload=finding["payload"],
                rationale=f"Re-verify finding {finding['finding_id']} (independent clean re-run).",
                confidence="low", source="heuristic",
                source_ref=reverify_ref(finding["finding_id"]),
            ))
        return Plan(candidates, [])

    # -- phases --------------------------------------------------------------
    def _recon(self, task: Task, assets: dict[str, list[Asset]], notes: list[str]) -> list[IntentCandidate]:
        candidates: list[IntentCandidate] = []
        primary = task.pinned_address or task.target_name
        if not assets.get("service"):
            candidates.append(IntentCandidate(
                type="port_scan", target=primary, payload={}, confidence="high",
                rationale=f"Map the open TCP surface of {primary} before service-specific enumeration.",
            ))
        unprobed = [a for a in assets.get("endpoint", [])
                    if a.value.get("discovered") == "link" and a.value.get("status") is None]
        for asset in unprobed[:10]:
            url = asset.value.get("url")
            if url:
                candidates.append(IntentCandidate(
                    type="http_probe", target=url, payload={}, confidence="medium",
                    rationale=f"Probe the linked page {url} for status and any forms.",
                    anchors=[self._anchor(asset)],
                ))
        if not assets.get("endpoint"):
            hosts = [primary]
            if task.target_name != primary and task.target_name not in hosts:
                hosts.append(task.target_name)
            for vhost in task.vhosts:
                if vhost and vhost not in hosts:
                    hosts.append(vhost)
            notes.append("no endpoint assets yet; probing conventional web roots")
            for host in hosts:
                if ":" in host and not host.startswith("["):
                    host = f"[{host}]"
                for scheme in ("http", "https"):
                    candidates.append(IntentCandidate(
                        type="http_probe", target=f"{scheme}://{host}/", payload={}, confidence="high",
                        rationale=f"Establish the HTTP baseline for {scheme}://{host}/ before any active testing.",
                    ))
        return candidates

    def _enum(self, task: Task, assets: dict[str, list[Asset]], notes: list[str]) -> list[IntentCandidate]:
        candidates: list[IntentCandidate] = []
        # Service-specific enumeration driven by the port scan's `service` assets.
        for svc in assets.get("service", []):
            port = svc.value.get("port")
            name = (svc.value.get("service") or "").lower()
            etype = _SERVICE_INTENT.get(port) or _SERVICE_INTENT_BY_NAME.get(name)
            if not etype:
                continue
            host = svc.value.get("host") or task.pinned_address or task.target_name
            anchor = [self._anchor(svc)]
            candidates.append(IntentCandidate(
                type=etype, target=f"{host}:{port}", payload={}, confidence="medium",
                rationale=f"Enumerate {name or etype.replace('_enum', '')} on {host}:{port}.",
                anchors=anchor,
            ))
        ports = sorted({svc.value.get("port") for svc in assets.get("service", []) if svc.value.get("port")})
        if ports:
            host = task.pinned_address or task.target_name
            anchors = [self._anchor(svc) for svc in assets.get("service", [])]
            candidates.append(IntentCandidate(
                type="service_enum", target=host, payload={"ports": ports}, confidence="medium",
                rationale=f"Run nmap default scripts against {len(ports)} open port(s) on {host} for service/AD enumeration.",
                anchors=anchors,
            ))
        endpoints = [a for a in assets.get("endpoint", []) if self._interesting(a)]
        root = next((a for a in endpoints if (urlparse(a.value.get("url") or "").path or "/").rstrip("/") == ""), None)
        if root:
            root_url = root.value.get("url") or ""
            candidates.append(IntentCandidate(
                type="content_discovery", target=root_url, payload={}, confidence="medium",
                rationale=f"Enumerate content below {root_url} using a bounded wordlist.",
                anchors=[self._anchor(root)],
            ))
        # Discovery (vuln_scan) stays broad, but the injection matrix is routed by what each
        # endpoint's input actually *is*: an `id` gets SQLi+IDOR, a `file` gets LFI, a login form
        # gets SQLi+NoSQLi. This is the bounded, deterministic encoding of "test every input, but
        # only for the classes the field suggests" instead of firing every class at every endpoint.
        for asset in endpoints[:10]:
            url = asset.value.get("url") or ""
            anchor = [self._anchor(asset)]
            if (asset.value.get("source") == "content_discovery"
                    and not asset.value.get("content_type")
                    and asset.value.get("status") not in (301, 302, 303, 307, 308)):
                candidates.append(IntentCandidate(
                    type="http_probe", target=url, payload={}, confidence="medium",
                    rationale=f"Probe {url} to extract any login/search forms before injection testing.",
                    anchors=anchor,
                ))
            candidates.append(IntentCandidate(
                type="vuln_scan", target=url, payload={"severities": list(self.config.nuclei_severities)},
                confidence="medium",
                rationale=f"Check {url} for known vulnerabilities with nuclei templates for the configured severities.",
                anchors=anchor,
            ))
            params = parse_qsl(urlparse(url).query, keep_blank_values=True)
            if not params:
                continue
            names = [n for n, _ in params[:5]]
            for itype in self._injection_intents(names, form=False):
                candidates.append(IntentCandidate(
                    type=itype, target=url, payload={}, confidence="low",
                    rationale=f"Test the query parameter(s) {', '.join(names)} of {url} ({itype}).",
                    anchors=anchor,
                ))
        for form in assets.get("parameter", [])[:6]:
            url = form.value.get("url")
            data = self._form_body(form.value)
            if not url or not data:
                continue
            anchor = [self._anchor(form)]
            fields = [f.get("name", "") for f in form.value.get("fields", []) if f.get("name")]
            method = form.value.get("method", "POST")
            for itype in self._injection_intents(fields, form=True):
                payload = {"data": data}
                if itype == "sqli_test":
                    payload["technique"] = "B"
                elif itype == "nosqli_test":
                    payload["method"] = method
                candidates.append(IntentCandidate(
                    type=itype, target=url, payload=payload, confidence="low",
                    rationale=f"Test the form field(s) {', '.join(fields) or '?'} of {url} ({itype}).",
                    anchors=anchor,
                ))
        for asset in assets.get("endpoint", [])[:30]:
            url = asset.value.get("url") or ""
            value = asset.value
            is_link = value.get("discovered") == "link" and value.get("status") is None
            is_redirect = value.get("status") in (301, 302, 303, 307, 308) and not value.get("content_type")
            if is_link or (assets.get("session") and is_redirect):
                candidates.append(IntentCandidate(
                    type="http_probe", target=url, payload={}, confidence="medium",
                    rationale=f"Probe {url} to extract any login/search forms.",
                    anchors=[self._anchor(asset)],
                ))
        base = task.target_name
        if base and not self._is_ip(base):
            candidates.append(IntentCandidate(
                type="vhost_discovery", target=task.pinned_address or base,
                payload={"domain": base}, confidence="low",
                rationale=f"Fuzz subdomains of {base} for additional virtual hosts.",
            ))
        for form in assets.get("parameter", [])[:10]:
            url = form.value.get("url")
            file_fields = form.value.get("file_fields") or []
            if url and file_fields:
                candidates.append(IntentCandidate(
                    type="upload_test", target=url,
                    payload={"field": file_fields[0], "filename": "aiszx_test.php"}, confidence="low",
                    rationale=f"Test the file upload field {file_fields[0]} on {url} for unrestricted upload.",
                    anchors=[self._anchor(form)],
                ))
        # JWT alg=none on auth-protected endpoints; unsafe deserialisation on JSON/XML APIs.
        for wall in assets.get("auth_required", []):
            wall_url = wall.value.get("url")
            if not wall_url:
                continue
            candidates.append(IntentCandidate(
                type="jwt_test", target=wall_url, payload={}, confidence="low",
                rationale=f"Test {wall_url} for the JWT alg=none signature bypass (auth wall detected).",
                anchors=[self._anchor(wall)],
            ))
        for ep in endpoints:
            ep_url = ep.value.get("url") or ""
            ctype = (ep.value.get("content_type") or "").lower()
            if not ep_url or not any(t in ctype for t in ("json", "xml")):
                continue
            candidates.append(IntentCandidate(
                type="deserialization_test", target=ep_url,
                payload={"content_type": "json" if "json" in ctype else "xml"}, confidence="low",
                rationale=f"Test {ep_url} for unsafe deserialisation (prototype pollution / phar).",
                anchors=[self._anchor(ep)],
            ))
        if not candidates:
            notes.append("no eligible services or web endpoints for enumeration")
        return candidates

    def _attack(self, task: Task, assets: dict[str, list[Asset]], notes: list[str]) -> list[IntentCandidate]:
        candidates: list[IntentCandidate] = []
        for vuln in assets.get("vulnerability", []):
            cve = (vuln.value.get("cve") or "").upper()
            module = self._module_for(vuln)
            if not cve and not module:
                continue
            host = vuln.value.get("host")
            if not host:
                url = vuln.value.get("url", "")
                host = urlparse(url).hostname or task.pinned_address or task.target_name
            payload = {"module": module} if module else {"cve": cve}
            candidates.append(IntentCandidate(
                type="exploit_check", target=host, payload=payload, confidence="medium",
                rationale=(f"Non-exploiting Metasploit `check` for {cve or module} on {host}; "
                           f"candidate came from {vuln.value.get('template') or 'a vulnerability scan'}."),
                anchors=[f"asset:vulnerability:{vuln.key}"],
            ))
        for vuln in assets.get("vulnerability", []):
            vtype = vuln.value.get("type")
            url = vuln.value.get("url")
            vector = {"sqli": "sqlmap", "cmdi": "commix"}.get(vtype or "")
            if not url or not vector:
                continue
            candidates.append(IntentCandidate(
                type="rce_command", target=url, payload={"vector": vector, "command": "id"},
                confidence="low",
                rationale=(f"Attempt to run `id` through the confirmed {vtype} vector on {url} "
                           "(post-exploitation; approval required)."),
                anchors=[f"asset:vulnerability:{vuln.key}"],
            ))
        for vuln in assets.get("vulnerability", []):
            if vuln.value.get("type") != "sqli":
                continue
            url = vuln.value.get("url")
            data = vuln.value.get("data")
            if not url or not data:
                continue
            candidates.append(IntentCandidate(
                type="sqli_dump", target=url,
                payload={"data": data, "table": "users", "limit": 20},
                confidence="low",
                rationale=f"Dump the users table through the confirmed SQLi on {url} to recover credential hashes.",
                anchors=[f"asset:vulnerability:{vuln.key}"],
            ))
        sqli_urls = {v.value.get("url") for v in assets.get("vulnerability", []) if v.value.get("type") == "sqli"}
        for vuln in assets.get("vulnerability", []):
            if vuln.value.get("type") != "nosql_injection":
                continue
            url = vuln.value.get("url")
            if not url or url in sqli_urls:
                continue
            parameter = vuln.value.get("parameter")
            form_data = vuln.value.get("data")
            payload: dict = {"technique": self.config.sqli.technique}
            if parameter:
                payload["parameter"] = parameter
            if form_data:
                payload["data"] = form_data
            candidates.append(IntentCandidate(
                type="sqli_test", target=url, payload=payload, confidence="low",
                rationale=(f"NoSQLi flagged {parameter or 'a field'} on {url} but SQLi was not confirmed; "
                           f"re-test as error/time-based SQL injection."),
                anchors=[f"asset:vulnerability:{vuln.key}"],
            ))

        for check in assets.get("fact", []):
            if check.value.get("intent_type") != "exploit_check":
                continue
            if not check.value.get("vulnerable"):
                continue
            module = check.value.get("module")
            host = check.value.get("host")
            if not module or not host:
                continue
            candidates.append(IntentCandidate(
                type="exploit_run", target=host,
                payload={"module": module, "command": "id", "payload": "cmd/unix/generic"},
                confidence="low",
                rationale=(f"The configured module confirmed {host} as vulnerable. Exploitation executes only `id` "
                           "and is intrusive; an analyst must approve it."),
                requires=[check.value.get("intent")] if check.value.get("intent") else [],
            ))
        for cred in assets.get("credential", []):
            if not cred.value.get("candidate"):
                continue
            username = cred.value.get("username")
            password = cred.value.get("password")
            host = cred.value.get("host") or task.pinned_address or task.target_name
            if not username or not password:
                continue
            for protocol in self._open_protocols(assets):
                candidates.append(IntentCandidate(
                    type="credential_validation", target=host,
                    payload={"protocol": protocol, "username": username, "password": password,
                             "domain": cred.value.get("domain", "")},
                    confidence="medium",
                    rationale=f"Validate the harvested credential {username} against {protocol} on {host}.",
                    anchors=[f"asset:credential:{cred.key}"],
                ))
        for cred in assets.get("credential", []):
            if not cred.value.get("valid") or not cred.value.get("password"):
                continue
            host = cred.value.get("host")
            protocol = cred.value.get("protocol")
            if not host or protocol not in ("smb", "ldap", "winrm", "ssh"):
                continue
            for command in ("whoami", "hostname"):
                candidates.append(IntentCandidate(
                    type="lateral_exec", target=host,
                    payload={"protocol": protocol, "username": cred.value.get("username"),
                             "password": cred.value.get("password"), "domain": cred.value.get("domain", ""),
                             "command": command},
                    confidence="medium",
                    rationale=(f"Read-only post-exploitation (`{command}`) with the already-validated credential "
                               f"for {cred.value.get('username')} over {protocol}."),
                    anchors=[f"asset:credential:{cred.key}"],
                ))
            if protocol == "smb":
                candidates.append(IntentCandidate(
                    type="mimikatz_dump", target=host,
                    payload={"username": cred.value.get("username"), "password": cred.value.get("password"),
                             "domain": cred.value.get("domain", "")},
                    confidence="medium",
                    rationale=f"Dump in-memory credentials from {host} with the validated SMB account {cred.value.get('username')}.",
                    anchors=[f"asset:credential:{cred.key}"],
                ))
                candidates.append(IntentCandidate(
                    type="windows_privesc_check", target=host,
                    payload={"username": cred.value.get("username"), "password": cred.value.get("password"),
                             "domain": cred.value.get("domain", "")},
                    confidence="medium",
                    rationale=f"Check {host} for common Windows privilege-escalation misconfigurations.",
                    anchors=[f"asset:credential:{cred.key}"],
                ))
            if protocol == "ssh":
                candidates.append(IntentCandidate(
                    type="ssh_privesc_check", target=host,
                    payload={"username": cred.value.get("username"), "password": cred.value.get("password")},
                    confidence="medium",
                    rationale=f"Enumerate Linux privilege-escalation paths on {host} over SSH.",
                    anchors=[f"asset:credential:{cred.key}"],
                ))
            domain = cred.value.get("domain", "")
            if domain:
                candidates.append(IntentCandidate(
                    type="kerberoast", target=host,
                    payload={"domain": domain, "username": cred.value.get("username"),
                             "password": cred.value.get("password")},
                    confidence="medium",
                    rationale=(f"Kerberoast the domain {domain} using the validated account "
                               f"{cred.value.get('username')} to look for weak service accounts."),
                    anchors=[f"asset:credential:{cred.key}"],
                ))
                candidates.append(IntentCandidate(
                    type="ad_recon", target=host,
                    payload={"domain": domain, "username": cred.value.get("username"),
                             "password": cred.value.get("password")},
                    confidence="medium",
                    rationale=f"Enumerate the AD credential graph (delegation, gMSA) for {domain}.",
                    anchors=[f"asset:credential:{cred.key}"],
                ))
                if cred.value.get("admin"):
                    candidates.append(IntentCandidate(
                        type="dcsync", target=host,
                        payload={"domain": domain, "username": cred.value.get("username"),
                                 "password": cred.value.get("password")},
                        confidence="low",
                        rationale=(f"The validated account {cred.value.get('username')} has admin rights; "
                                   "replicate the domain credentials via DCSync."),
                        anchors=[f"asset:credential:{cred.key}"],
                    ))
        for h in assets.get("hash", []):
            if h.value.get("kind") != "nt":
                continue
            host = h.value.get("host") or task.pinned_address or task.target_name
            candidates.append(IntentCandidate(
                type="pass_the_hash", target=host,
                payload={"protocol": "smb", "username": h.value.get("username"),
                         "hash": h.value.get("hash"), "domain": h.value.get("domain", ""),
                         "command": "whoami"},
                confidence="medium",
                rationale=(f"Use the replicated NTLM hash for {h.value.get('username')} to move laterally "
                           f"to {host}."),
                anchors=[f"asset:hash:{h.key}"],
            ))
        for h in assets.get("hash", []):
            htype = h.value.get("kind")
            hv = h.value.get("hash")
            if htype in ("md5", "sha1", "nt", "bcrypt") and hv:
                candidates.append(IntentCandidate(
                    type="hash_crack", target=h.value.get("host") or task.pinned_address or task.target_name,
                    payload={"hash": hv, "type": htype, "username": h.value.get("username") or ""},
                    confidence="low",
                    rationale=f"Attempt to crack the {htype} hash for {h.value.get('username') or 'an unknown user'}.",
                    anchors=[f"asset:hash:{h.key}"],
                ))
        for ep in assets.get("endpoint", []):
            hostname = (urlparse(ep.value.get("url") or "").hostname or "").lower()
            if not any(t in hostname for t in ("mattermost", "chat", "jira", "confluence")):
                continue
            for cred in assets.get("credential", []):
                if not (cred.value.get("valid") and cred.value.get("password")):
                    continue
                candidates.append(IntentCandidate(
                    type="mattermost_harvest", target=ep.value.get("url"),
                    payload={"username": cred.value.get("username"), "password": cred.value.get("password")},
                    confidence="medium",
                    rationale=f"Harvest credentials from {hostname} using the validated account {cred.value.get('username')}.",
                    anchors=[self._anchor(ep), f"asset:credential:{cred.key}"],
                ))
        if self.config.allow_bruteforce and self.config.bruteforce_wordlist:
            host = task.pinned_address or task.target_name
            for proto, _ in self._bruteforce_targets(assets, host):
                for username in self.config.bruteforce_users:
                    candidates.append(IntentCandidate(
                        type="bruteforce", target=host,
                        payload={"protocol": proto, "username": username,
                                 "wordlist": self.config.bruteforce_wordlist},
                        confidence="low",
                        rationale=(f"Password-guessing brute force ({username} over {proto} on {host}) "
                                   f"using {self.config.bruteforce_wordlist}. WARNING: this can lock "
                                   f"accounts and generate heavy, detectable traffic; only run it against "
                                   f"targets you are authorised to test that do not enforce lockout."),
                    ))
        if task.objective in ("credentials", "ad", "full"):
            notes.append("credential and AD attacks need supplied credentials; none were added automatically")
        return candidates

    def _post(self, task: Task, assets: dict[str, list[Asset]], notes: list[str]) -> list[IntentCandidate]:
        candidates: list[IntentCandidate] = []
        for sess in assets.get("session", []):
            host = sess.value.get("host") or task.pinned_address or task.target_name
            candidates.append(IntentCandidate(
                type="post_session", target=host,
                payload={"module": "post/multi/recon/local_exploit_suggester",
                         "session": sess.value.get("msf_session_id")},
                confidence="medium",
                rationale=(f"Run local_exploit_suggester against session {sess.value.get('msf_session_id')} "
                           f"on {host} to find escalation paths."),
                anchors=[self._anchor(sess)],
            ))
        for fh in assets.get("foothold", []):
            if not fh.value.get("confirmed"):
                continue
            vector = fh.value.get("vector")
            url = fh.value.get("url")
            host = fh.value.get("host") or task.pinned_address or task.target_name
            if not url or vector not in ("sqlmap", "commix", "webshell"):
                continue
            anchor = [self._anchor(fh)]
            candidates.append(IntentCandidate(
                type="post_recon", target=url, payload={"vector": vector}, confidence="medium",
                rationale=f"Run read-only post-exploitation enumeration through the foothold on {host}.",
                anchors=anchor,
            ))
            candidates.append(IntentCandidate(
                type="local_privesc_check", target=url, payload={"vector": vector}, confidence="medium",
                rationale=f"Enumerate local privilege-escalation candidates through the foothold on {host}.",
                anchors=anchor,
            ))
            if self.config.lhost:
                candidates.append(IntentCandidate(
                    type="reverse_shell", target=host,
                    payload={"payload": "linux/x64/meterpreter/reverse_tcp",
                             "lhost": self.config.lhost, "lport": str(self.config.lport)},
                    confidence="medium",
                    rationale=f"Upgrade the foothold on {host} to a persistent session via a reverse shell.",
                    anchors=anchor,
                ))
        if not candidates:
            notes.append("no confirmed foothold or session yet; post-exploitation waits")
        return candidates

    @staticmethod
    def _anchor(asset: Asset) -> str:
        """The exploration-graph node id for an asset; anchors must match what ``OffensiveStore.add_asset`` creates."""
        return f"asset:{asset.kind}:{asset.key}"

    def _authenticated(self, task: Task, assets: dict[str, list[Asset]], store) -> list[IntentCandidate]:
        candidates: list[IntentCandidate] = []
        walls = {a.value.get("service") for a in assets.get("auth_required", [])}
        if not walls:
            return candidates
        creds = store.credentials_for(task.target_id)
        if not creds:
            return candidates
        host = task.pinned_address or task.target_name
        for cred in creds:
            proto = cred["protocol"]
            if proto not in walls:
                continue
            if proto == "http":
                for wall in assets.get("auth_required", []):
                    url = wall.value.get("url")
                    if not url or wall.value.get("service") != "http":
                        continue
                    if wall.value.get("login_form"):
                        candidates.append(IntentCandidate(
                            type="web_login", target=url,
                            payload={"username": cred["username"], "password": cred["password"]},
                            confidence="medium",
                            rationale=f"Log into the web form at {url} as {cred['username']} to obtain an authenticated session.",
                            anchors=[self._anchor(wall)],
                        ))
                    else:
                        candidates.append(IntentCandidate(
                            type="authenticated_scan", target=url,
                            payload={"protocol": "http", "username": cred["username"], "password": cred["password"]},
                            confidence="medium",
                            rationale=f"Re-scan {url} with the supplied HTTP credential {cred['username']}.",
                            anchors=[self._anchor(wall)],
                        ))
            else:
                candidates.append(IntentCandidate(
                    type="credential_validation", target=host,
                    payload={"protocol": proto, "username": cred["username"], "password": cred["password"], "domain": ""},
                    confidence="medium",
                    rationale=f"Validate the supplied {proto} credential {cred['username']} against the authenticated surface on {host}.",
                ))
        return candidates

    @staticmethod
    def _interesting(asset: Asset) -> bool:
        status = asset.value.get("status")
        ctype = (asset.value.get("content_type") or "").lower()
        url = (asset.value.get("url") or "").lower()
        segments = [s for s in (urlparse(url).path or "/").split("/") if s]
        if any(s in ("css", "js", "images", "img", "fonts", "assets", "static", "media") for s in segments):
            return False
        if any(url.endswith(e) for e in (".css", ".js", ".ico", ".png", ".jpg", ".jpeg", ".gif",
                                         ".svg", ".woff", ".ttf", ".woff2", ".map", ".txt")):
            return False
        return status in (200, 201, 204, 401, 403) and (
            not ctype or any(t in ctype for t in ("html", "text", "json", "xml", "javascript")))

    @staticmethod
    def _injection_intents(param_names: list[str], *, form: bool) -> list[str]:
        """Route input names to the bounded set of injection intents worth running.

        Names are tokenised on ``_-. `` so ``user_id`` matches ``user`` and ``id`` but ``username``
        does not. Unknown names fall back to SQLi+XSS for GET and SQLi+NoSQLi for forms, the two most
        universal classes, rather than the full six-class matrix.
        """
        allowed = _FORM_INTENTS if form else _QUERY_INTENTS
        intents: list[str] = []
        for name in param_names:
            tokens = set(re.split(r"[ _.-]+", (name or "").lower()))
            for hint, itype in _PARAM_HINTS:
                if hint in tokens and itype in allowed and itype not in intents:
                    intents.append(itype)
        if not intents:
            intents = ["sqli_test", "nosqli_test"] if form else ["sqli_test", "xss_test"]
        return intents[:4]

    @staticmethod
    def _form_body(form: dict) -> str:
        return "&".join(f"{f.get('name', '')}={i + 1}" for i, f in enumerate(form.get("fields", [])) if f.get("name"))

    @staticmethod
    def _is_ip(value: str) -> bool:
        try:
            ip_address(value)
            return True
        except ValueError:
            return False

    # -- helpers -------------------------------------------------------------
    def _module_for(self, vuln: Asset) -> str | None:
        cve = (vuln.value.get("cve") or "").upper()
        if cve and cve in self.config.exploit_modules:
            return self.config.exploit_modules[cve]
        module = vuln.value.get("module")
        if module in set(self.config.exploit_modules.values()):
            return module
        return None


    @staticmethod
    def _open_protocols(assets: dict[str, list[Asset]]) -> list[str]:
        """Map discovered open services to the protocols ``credential_validation`` can target."""
        protos: list[str] = []
        for svc in assets.get("service", []):
            port = svc.value.get("port")
            name = (svc.value.get("service") or "").lower()
            if port in (445, 139) or name in ("smb", "microsoft-ds", "netbios-ssn"):
                protos.append("smb")
            elif port == 22 or name == "ssh":
                protos.append("ssh")
            elif port in (389, 636) or name in ("ldap", "ldaps"):
                protos.append("ldap")
            elif port == 5985 or name == "winrm":
                protos.append("winrm")
            elif port == 21 or name == "ftp":
                protos.append("ftp")
            elif port == 3306 or name in ("mysql", "mariadb"):
                protos.append("mysql")
            elif port == 1433 or name in ("mssql", "ms-sql-s", "ms-sql-m"):
                protos.append("mssql")
        return list(dict.fromkeys(protos))


    @staticmethod
    def _bruteforce_targets(assets: dict[str, list[Asset]], host: str) -> list[tuple[str, str]]:
        targets: list[tuple[str, str]] = []
        for svc in assets.get("service", []):
            port = svc.value.get("port")
            name = (svc.value.get("service") or "").lower()
            proto = None
            if port == 21 or name == "ftp":
                proto = "ftp"
            elif port == 22 or name == "ssh":
                proto = "ssh"
            elif port in (445, 139) or name in ("smb", "microsoft-ds"):
                proto = "smb"
            elif port == 3306 or name in ("mysql", "mariadb"):
                proto = "mysql"
            if proto:
                targets.append((proto, host))
        return list(dict.fromkeys(targets))

