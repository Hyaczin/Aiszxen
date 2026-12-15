"""Read-only AD directory inventory: run tools, parse, populate the domain model.

The heavy lifting is delegated to :mod:`aiszx.ad.parsers` (structured output) and
:class:`aiszx.ad.store.AdStore` (persistence); this module wires them together and, for the LDAP
path, drives ``ldapsearch`` through the same ``ProcessRunner`` the rest of the tooling uses.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from aiszx.ad import findings, parsers, paths
from aiszx.ad.store import AdStore
from aiszx.assessment.model import SEVERITIES
from aiszx.core.process import ProcessRunner
from aiszx.modules import _svc


def ingest_directory(store: AdStore, engagement_id: str, domain: str, objects: list[dict], *,
                     relationships: list[dict] | None = None, source: str = "manual",
                     checks: dict[str, str] | None = None) -> dict:
    """Populate the domain model from parsed directory data. Returns a summary dict."""
    did = store.upsert_domain(engagement_id, domain, source=source)
    counts = {"user": 0, "group": 0, "computer": 0, "other": 0}
    for obj in objects:
        kind = obj.get("kind") or "other"
        store.record_object(did, kind, obj["name"], sam_account=obj.get("sam_account"),
                            upn=obj.get("upn"), sid=obj.get("sid"),
                            description=obj.get("description"), source=source)
        counts[kind] = counts.get(kind, 0) + 1
    rel_count = 0
    for rel in (relationships or []):
        store.record_relationship(did, rel.get("subject", ""), rel.get("relation", ""),
                                  rel.get("object", ""), source=source)
        rel_count += 1
    for check, outcome in (checks or {}).items():
        store.record_coverage(did, check, outcome)
    return {"domain": domain, "objects": counts, "relationships": rel_count,
            "coverage": dict(checks or {})}


def run_ldap_inventory(store: AdStore, engagement_id: str, address: str, *, port: int = 389,
                       runner: ProcessRunner | None = None, username: str | None = None,
                       password: str | None = None, source: str = "ldap") -> dict:
    """Run read-only LDAP queries against a DC and ingest the directory inventory.

    Anonymous by default; supply ``username``/``password`` for authenticated depth. Returns
    ``{"ok", "domain", "objects", "coverage", "error"}``.
    """
    runner = runner or ProcessRunner()
    url = f"ldap://{address}:{port}"
    base = ["ldapsearch", "-LLL", "-x", "-H", url, "-o", "nettimeout=10"]
    if username:
        base += ["-D", username]
    if password:
        base += ["-w", password]

    r = runner.run([*base, "-s", "base", "-b", "", "(objectClass=*)", "defaultNamingContext"], timeout=30)
    dn = None
    if r.ok:
        for e in _svc.parse_ldif(r.stdout):
            dn = (e.get("defaultNamingContext") or [None])[0]
            if dn:
                break
    domain = _svc.dn_to_domain(dn) if dn else None
    if not domain:
        return {"ok": False, "error": "could not discover the AD domain from RootDSE (anonymous LDAP refused?)"}

    objects: list[dict] = []
    checks = {"domain_identification": "completed"}
    for objclass, label in (("user", "users_and_computers"), ("group", "groups")):
        r = runner.run([*base, "-s", "sub", "-b", dn, f"(objectClass={objclass})",
                        "sAMAccountName", "userPrincipalName", "description"], timeout=60)
        if not r.ok:
            checks[label] = "failed"
            continue
        entries = _svc.parse_ldif(r.stdout)
        objects.extend(parsers.objects_from_ldif(entries))
        checks[label] = "completed" if entries else "no_results"

    summary = ingest_directory(store, engagement_id, domain, objects, source=source, checks=checks)
    summary["ok"] = True
    return summary


def render_report(store: AdStore, engagement_id: str) -> str:
    """Render a Markdown domain-level AD report from the stored domain model."""
    domains = store.domains(engagement_id)
    lines = ["# Active Directory assessment", ""]
    for d in domains:
        lines.append(f"## Domain {d['dns_domain']}")
        if d["netbios_name"]:
            lines.append(f"- NetBIOS name: {d['netbios_name']}")
        if d["domain_sid"]:
            lines.append(f"- Domain SID: {d['domain_sid']}")
        lines.append("")
        for kind, label in (("user", "Users"), ("group", "Groups"), ("computer", "Computers")):
            objs = store.objects(d["id"], kind=kind)
            lines.append(f"### {label} ({len(objs)})")
            for o in objs[:200]:
                sam = o.get("sam_account") or ""
                lines.append(f"- {o['name']}" + (f" ({sam})" if sam and sam != o["name"] else ""))
            if len(objs) > 200:
                lines.append(f"- … {len(objs) - 200} more")
            lines.append("")
        cov = store.coverage(d["id"])
        if cov:
            lines.append("### Coverage")
            for c in cov:
                lines.append(f"- {c['check_key']}: {c['outcome']}" + (f" — {c['note']}" if c.get("note") else ""))
            lines.append("")
    if not domains:
        lines.append("No AD domains recorded. Run `ad inventory <dc>` to enumerate a directory.")
        return "\n".join(lines).rstrip() + "\n"

    drafts = findings.finding_drafts(store, engagement_id)
    if drafts:
        lines.append("## Findings")
        lines.append("")
        for fd in sorted(drafts, key=lambda f: (-SEVERITIES.index(f.severity), f.rule_id, f.title)):
            lines.append(f"- **[{fd.rule_id}] {fd.title}** — {fd.severity}/{fd.classification}")
            lines.append(f"  - {fd.description}")
            if fd.recommendation:
                lines.append(f"  - Recommendation: {fd.recommendation}")
        lines.append("")
    lines.extend(paths.paths_section(store, engagement_id))
    return "\n".join(lines).rstrip() + "\n"


def ingest_bloodhound(store: AdStore, engagement_id: str, data, *, domain: str | None = None,
                      source: str = "bloodhound") -> dict:
    """Ingest a parsed BloodHound collection (objects, memberships, trusts, delegation)."""
    objects = parsers.bloodhound_to_inventory(data)
    memberships = parsers.bloodhound_relationships(data)
    trusts = parsers.bloodhound_trusts(data)
    delegation = parsers.bloodhound_delegation(data)
    acls = parsers.bloodhound_acls(data)
    gpo_links = parsers.bloodhound_gpo_links(data)
    containers = parsers.bloodhound_containers(data)
    relationships = memberships + trusts + delegation + acls + gpo_links + containers
    if domain is None:
        for o in objects:
            upn = o.get("upn")
            if upn and "@" in str(upn):
                domain = str(upn).split("@", 1)[1].lower()
                break
    if domain is None:
        for o in objects:
            if "@" in o["name"]:
                domain = o["name"].split("@", 1)[1].lower()
                break
    if not domain:
        return {"ok": False, "error": "no domain in the BloodHound collection"}
    checks = {
        "bloodhound_collection": "completed",
        "relationship_analysis": "completed" if memberships else "no_results",
        "trust_enumeration": "completed" if trusts else "no_results",
        "delegation_review": "completed" if delegation else "no_results",
        "acl_analysis": "completed" if acls else "no_results",
        "gpo_analysis": "completed" if gpo_links else "no_results",
        "container_analysis": "completed" if containers else "no_results",
    }
    summary = ingest_directory(store, engagement_id, domain, objects, relationships=relationships,
                               source=source, checks=checks)
    summary["ok"] = True
    return summary


def ingest_certipy(store: AdStore, engagement_id: str, domain: str, templates: list[dict], *,
                   source: str = "certipy") -> dict:
    """Record ADCS ESC findings as relationships and coverage for a domain."""
    did = store.upsert_domain(engagement_id, domain, source=source)
    for t in templates:
        store.record_relationship(did, t.get("template") or domain, "adcs_vulnerable",
                                  t.get("esc") or "ESC", source=source)
    store.record_coverage(did, "adcs_review", "completed" if templates else "no_results")
    return {"ok": True, "domain": domain, "adcs_findings": len(templates)}


def _read_collection(out_dir: Path) -> dict:
    """Merge the ``data`` arrays of every ``*.json`` a BloodHound collector wrote."""
    merged: list[dict] = []
    if out_dir.is_dir():
        for f in sorted(out_dir.glob("*.json")):
            try:
                obj = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(obj, dict) and isinstance(obj.get("data"), list):
                merged.extend(obj["data"])
    return {"data": merged}


def run_bloodhound_inventory(store: AdStore, engagement_id: str, address: str, *, domain: str,
                             username: str, password: str, runner: ProcessRunner | None = None,
                             out_dir: str | Path | None = None, source: str = "bloodhound") -> dict:
    """Run headless BloodHound.py collection and ingest objects + memberships."""
    runner = runner or ProcessRunner()
    out = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="aiszx-bh-"))
    argv = ["bloodhound-python", "-c", "All", "-u", username, "-p", password, "-d", domain,
            "-dc", address, "--dns-tcp", "-o", str(out)]
    r = runner.run(argv, timeout=300)
    if not r.ok:
        return {"ok": False, "error": r.error or f"bloodhound-python exited {r.returncode}"}
    return ingest_bloodhound(store, engagement_id, _read_collection(out), domain=domain, source=source)


def run_certipy_assessment(store: AdStore, engagement_id: str, address: str, *, domain: str,
                           username: str, password: str, runner: ProcessRunner | None = None,
                           source: str = "certipy") -> dict:
    """Run ``certipy find`` (read-only) and ingest ADCS ESC findings."""
    runner = runner or ProcessRunner()
    argv = ["certipy", "find", "-u", f"{username}@{domain}", "-p", password, "-dc-ip", address,
            "-vulnerable", "-stdout", "-enabled"]
    r = runner.run(argv, timeout=300)
    if not r.ok:
        did = store.upsert_domain(engagement_id, domain, source=source)
        store.record_coverage(did, "adcs_review", "failed", note=r.error or "certipy failed")
        return {"ok": False, "error": r.error or f"certipy exited {r.returncode}"}
    return ingest_certipy(store, engagement_id, domain, parsers.certipy_templates(r.stdout), source=source)


def run_bloodyad_inspection(store: AdStore, engagement_id: str, address: str, *, domain: str,
                            username: str, password: str, runner: ProcessRunner | None = None,
                            query: str = "trusts", source: str = "bloodyad") -> dict:
    """Run a read-only ``bloodyAD get <query>`` inspection and record coverage.

    For ``query="trusts"`` the domain-like tokens in the output are also parsed (best-effort) and
    recorded as ``trusts`` relationships; other queries are captured as coverage only.
    """
    runner = runner or ProcessRunner()
    argv = ["bloodyAD", "--host", address, "-d", domain, "-u", username, "-p", password,
            "get", query]
    r = runner.run(argv, timeout=120)
    did = store.upsert_domain(engagement_id, domain, source=source)
    check_key = f"bloodyad_{query}"
    if not r.ok:
        store.record_coverage(did, check_key, "failed", note=r.error or "bloodyAD failed")
        return {"ok": False, "error": r.error or f"bloodyAD exited {r.returncode}"}
    rel_count = 0
    if query == "trusts":
        for t in parsers.parse_bloodyad_trusts(r.stdout):
            if t.lower() != (domain or "").lower():
                store.record_relationship(did, domain, "trusts", t, source=source)
                rel_count += 1
    lines = r.stdout.splitlines() if r.stdout else []
    note = f"returned {len(lines)} line(s)" + (f", {rel_count} trust(s)" if rel_count else "")
    store.record_coverage(did, check_key, "completed", note=note if lines else None)
    return {"ok": True, "domain": domain, "check": check_key, "trusts": rel_count}
