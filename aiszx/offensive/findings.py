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

#: Confirmed web-attack vulnerabilities promoted to reportable findings, keyed by the
#: ``value["type"]`` a web adapter records on its ``vulnerability`` asset. Each maps to
#: (label, severity, impact, recommendation).
_WEB_VULNS = {
    "sqli": ("SQL injection", "high",
             "Data exfiltration or remote code execution.", "Use parameterised queries / input validation."),
    "cmdi": ("Command injection", "high",
             "Arbitrary command execution on the target.", "Validate and sanitise input; avoid shelling out with user data."),
    "xxe": ("XXE injection", "high",
            "Local file disclosure or SSRF via XML entities.", "Disable external entity / DTD resolution in the XML parser."),
    "lfi": ("Local file inclusion", "high",
            "Local file disclosure or code execution.", "Validate and sanitise file-path input; restrict to an allow-list."),
    "xss": ("Cross-site scripting", "medium",
            "Script execution in a victim's browser.", "Contextually encode output and sanitise input."),
    "ssrf": ("Server-side request forgery", "high",
             "Requests to internal resources from the target.", "Allow-list outbound hosts and validate URLs."),
    "ssti": ("Server-side template injection", "high",
             "Remote code execution via the template engine.", "Avoid evaluating user input in templates."),
    "nosql_injection": ("NoSQL injection", "high",
                        "Authentication bypass or data disclosure.", "Validate and sanitise input; use parameterised queries."),
    "idor": ("Insecure direct object reference", "medium",
             "Access to objects the caller is not authorised to view or modify.",
             "Enforce per-object authorisation checks; avoid sequential/predictable identifiers."),
    "jwt_alg_none": ("JWT signature bypass (alg=none)", "high",
                     "Forgery of identity claims by stripping the signature.", "Reject alg=none and pin the expected signing algorithm."),
    "deserialization": ("Insecure deserialisation", "high",
                        "Code execution or data tampering via unsafe object deserialisation.", "Avoid deserialising untrusted input; use safe serialisers."),
    "type_juggling": ("Type-juggling authentication bypass", "high",
                      "Authentication bypass via PHP loose comparison of secret hashes.", "Use strict comparisons (===) for secrets and hashes."),
    "git_exposure": ("Exposed .git repository", "high",
                     "Source code, configuration and historical secrets may be reconstructed.", "Block access to /.git/ and rotate exposed secrets."),
}

#: Confirmed Active Directory credential-graph observations promoted to reportable findings, keyed
#: by the ``value["type"]`` an ``ad_recon`` adapter records on its ``ad_observation`` asset.
_AD_FINDINGS = {
    "unconstrained_delegation": ("Unconstrained Kerberos delegation configured", "high",
                                 "An account trusted for unconstrained delegation can be impersonated to any service.",
                                 "Remove unconstrained delegation or replace it with resource-based constrained delegation."),
    "constrained_delegation": ("Constrained Kerberos delegation configured", "medium",
                               "A service allowed to delegate can be abused to impersonate users to specific services (S4U).",
                               "Review and restrict the services each account may delegate to."),
    "gmsa_account": ("Group Managed Service Account present", "medium",
                     "A readable gMSA account's password can be retrieved and used to authenticate as that account.",
                     "Restrict who may read the gMSA password (msDS-ManagedPassword)."),
}


def _privesc_draft(value: dict) -> FindingDraft | None:
    """A privesc-enumeration asset becomes a finding only when candidate escalation paths exist."""
    host = value.get("host") or value.get("url") or "the target"
    candidates: list[str] = [str(f) for f in (value.get("flags") or []) if f]
    suid = value.get("suid") or []
    if suid:
        candidates.append(f"{len(suid)} SUID binary(ies)")
    caps = value.get("capabilities") or value.get("caps") or []
    if caps:
        candidates.append(f"{len(caps)} file capability(ies)")
    if value.get("sudo"):
        candidates.append("passwordless/root sudo available")
    sudo_binaries = value.get("sudo_binaries") or []
    if sudo_binaries:
        candidates.append(f"{len(sudo_binaries)} sudoable binary(ies)")
    kernel = value.get("kernel")
    if kernel:
        candidates.append(f"kernel {kernel} (check for known exploits)")
    if not candidates:
        return None
    high = any(tok in " ".join(candidates).lower()
               for tok in ("alwaysinstallelevated", "nopasswd", "docker", "seimpersonate", "sedebug", "(all"))
    return FindingDraft(
        rule_id="OFF-PRIVESC-001",
        title=f"Local privilege-escalation candidates on {host}",
        severity="high" if high else "medium",
        confidence="medium", classification=POTENTIAL,
        description="Privilege-escalation enumeration surfaced candidate escalation paths (not yet exploited).",
        impact="A candidate path may allow an attacker to escalate to local administrator/root.",
        recommendation="Remediate the misconfiguration and confirm whether any path is actually exploitable.",
        next_steps=["Review each candidate and confirm exploitability within scope."],
        service_key=host, location=host,
        discriminator="; ".join(candidates)[:240], details=value,
    )


def _ad_observation_draft(value: dict) -> FindingDraft | None:
    ftype = value.get("type")
    if ftype not in _AD_FINDINGS:
        return None
    label, severity, impact, recommendation = _AD_FINDINGS[ftype]
    host = value.get("host") or value.get("url") or "the domain"
    return FindingDraft(
        rule_id="OFF-AD-001",
        title=f"{label} on {host}",
        severity=severity, confidence="medium", classification=POTENTIAL,
        description=value.get("evidence") or f"{label} was observed.",
        impact=impact, recommendation=recommendation,
        next_steps=["Confirm exploitability and impact within scope."],
        service_key=host, location=host,
        discriminator=value.get("account") or value.get("detail") or "", details=value,
    )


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
    if kind == "privesc":
        return _privesc_draft(value)
    if kind == "vulnerability":
        vtype = value.get("type")
        if vtype in _WEB_VULNS:
            label, severity, impact, recommendation = _WEB_VULNS[vtype]
            return FindingDraft(
                rule_id="OFF-INJ-001",
                title=f"{label} confirmed on {value.get('url')}",
                severity=severity, confidence="high", classification=CONFIRMED,
                description=value.get("evidence") or f"{label} was confirmed.",
                impact=impact,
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
    if kind == "ad_observation":
        return _ad_observation_draft(value)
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

