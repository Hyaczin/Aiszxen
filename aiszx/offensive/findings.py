"""Finding-verification gate: promote confirmed offensive assets to reportable findings.

The offensive runner records every observation in its exploration graph (assets and facts), but the
shared ``findings`` table is what feeds reports. This module maps *confirmed* graph assets — valid
credentials, code-execution footholds, recovered hashes, confirmed injections and anonymous access —
into :class:`~aiszx.assessment.model.FindingDraft` objects the runner stores via
``OffensiveStore.record_finding``. Hypotheses (e.g. nuclei matches without a CVE) are recorded too,
but with an ``unverified_hypothesis`` classification so they never read as confirmed.
"""

from __future__ import annotations

from aiszx.assessment.model import CONFIRMED, HYPOTHESIS, POTENTIAL, FindingDraft
from aiszx.offensive.models import Asset


def drafts_from_assets(assets: list[Asset]) -> list[tuple[FindingDraft, Asset]]:
    """Return a (draft, source asset) pair for every asset that should become a finding."""
    out: list[tuple[FindingDraft, Asset]] = []
    for asset in assets:
        draft = _draft(asset)
        if draft is not None:
            out.append((draft, asset))
    return out


def _draft(asset: Asset) -> FindingDraft | None:
    kind, value = asset.kind, asset.value
    if kind == "credential" and value.get("valid"):
        host, protocol, username = value.get("host"), value.get("protocol"), value.get("username")
        return FindingDraft(
            rule_id="OFF-CRED-001", title=f"Valid {protocol or 'service'} credentials for {username}",
            severity="high", confidence="high", classification=CONFIRMED,
            description=f"Credentials for {username} were accepted over {protocol or 'an authenticated service'} on {host}.",
            impact="An attacker holding these credentials can authenticate and may move further.",
            recommendation="Rotate the credential and audit where it is used.",
            next_steps=[f"Verify authenticated access as {username} on {host}."],
            service_key=f"{protocol}/{host}" if protocol else host, location=host,
            discriminator=username or "", details=value,
        )
    if kind == "foothold" and value.get("confirmed"):
        host, vector = value.get("host"), value.get("vector")
        return FindingDraft(
            rule_id="OFF-RCE-001", title=f"Remote command execution foothold via {vector}",
            severity="critical", confidence="high", classification=CONFIRMED,
            description=f"A read-only command executed on {host} through the {vector} vector.",
            impact="Attacker code execution on the target.",
            recommendation="Remediate the underlying injection/execution vector.",
            next_steps=["Enumerate the host and enumerate escalation paths."],
            service_key=host, location=host, discriminator=vector or "", details=value,
        )
    if kind == "hash":
        htype = str(value.get("kind", "credential")).upper()
        username, host = value.get("username"), value.get("host")
        return FindingDraft(
            rule_id="OFF-HASH-001", title=f"Recovered {htype} credential material for {username}",
            severity="high", confidence="high", classification=CONFIRMED,
            description=f"A {htype} credential hash for {username} was recovered from {host}.",
            impact="The material may be cracked or relayed to authenticate as the account.",
            recommendation="Reset the account password and investigate lateral movement.",
            next_steps=["Attempt authorised offline cracking or relay."],
            service_key=host, location=host, discriminator=username or "", details=value,
        )
    if kind == "vulnerability":
        vtype = value.get("type")
        if vtype in ("sqli", "cmdi", "xxe"):
            label = {"sqli": "SQL", "cmdi": "Command", "xxe": "XXE"}[vtype]
            recommendation = {"sqli": "Use parameterised queries / input validation.",
                              "cmdi": "Validate and sanitise input; avoid shelling out with user data.",
                              "xxe": "Disable external entity / DTD resolution in the XML parser."}[vtype]
            return FindingDraft(
                rule_id="OFF-INJ-001",
                title=f"{label} injection confirmed on {value.get('url')}",
                severity="high", confidence="high", classification=CONFIRMED,
                description=value.get("evidence") or f"A {vtype} injection was confirmed.",
                impact="Data exfiltration or remote code execution.",
                recommendation=recommendation,
                next_steps=["Confirm the exploit depth and impact."],
                service_key=value.get("url"), location=value.get("url"),
                discriminator=value.get("parameter") or value.get("mode") or "", details=value,
            )
        cve = value.get("cve")
        severity = value.get("severity") or "info"
        classification = POTENTIAL if cve else HYPOTHESIS
        return FindingDraft(
            rule_id="OFF-VULN-001",
            title=f"{value.get('name') or value.get('template') or 'Vulnerability'} on {value.get('url')}",
            severity=severity, confidence="medium" if cve else "low", classification=classification,
            description=value.get("description") or f"Nuclei matched {value.get('template') or 'a template'}.",
            impact="A potentially exploitable known vulnerability.",
            recommendation="Verify the match manually before acting.",
            next_steps=["Confirm the vulnerability and its exploitability."],
            service_key=value.get("url"), location=value.get("url"),
            discriminator=value.get("template") or "", details=value,
        )
    if kind == "finding":
        ftype = value.get("type")
        if ftype == "ftp_anonymous":
            return _observed("OFF-FTP-001", "Anonymous FTP access allowed", value,
                            "Anonymous FTP login was accepted.", value.get("host"))
        if ftype == "smb_anonymous":
            return _observed("OFF-SMB-001", "Anonymous SMB share listing", value,
                            "SMB shares were listed without credentials.", value.get("host"))
        if ftype == "snmp_public":
            return _observed("OFF-SNMP-001", "Public SNMP community string", value,
                            "The public SNMP community string responded.", value.get("host"))
    return None


def _observed(rule_id: str, title: str, value: dict, description: str, location) -> FindingDraft:
    return FindingDraft(
        rule_id=rule_id, title=title, severity="medium", confidence="high", classification=CONFIRMED,
        description=description, impact="Information disclosure or unauthorised access.",
        recommendation="Disable anonymous/public access and review exposed data.",
        next_steps=["Review what was exposed."],
        service_key=location, location=location, details=value,
    )

