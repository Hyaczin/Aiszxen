"""Deterministic AD findings: turn stored domain data into reportable :class:`FindingDraft`\\ s.

Reuses the shared finding model and the existing ``ADCS-001`` rule, and adds ``AD-010``..``AD-015``
for the credential-graph observations the read-only collectors record. Pure and testable; rule
firing is deterministic (every matching observation produces a finding), never delegated to an LLM.
"""

from __future__ import annotations

from aiszx.assessment.model import CONFIRMED, POTENTIAL, FindingDraft

DCSYNC_RIGHTS = {"acl_getchanges", "acl_getchangesall"}
_DANGEROUS_ACL = {
    "acl_genericall": "GenericAll", "acl_writedacl": "WriteDacl", "acl_writeowner": "WriteOwner",
    "acl_owns": "Owns", "acl_forcechangepassword": "ForceChangePassword",
}


def finding_drafts(store, engagement_id: str) -> list[FindingDraft]:
    """Deterministic AD finding drafts from the stored domain model."""
    drafts: list[FindingDraft] = []
    for d in store.domains(engagement_id):
        domain = d["dns_domain"]
        rels = store.relationships(d["id"])
        drafts.extend(_delegation(domain, rels))
        drafts.extend(_acl(domain, rels))
        drafts.extend(_trusts(domain, rels))
        drafts.extend(_adcs(domain, rels))
    return drafts


def _delegation(domain: str, rels: list[dict]) -> list[FindingDraft]:
    out: list[FindingDraft] = []
    seen: set[tuple[str, str]] = set()
    for r in rels:
        rel, subject, obj = r["relation"], r["subject"], r["object"]
        if rel not in ("unconstrained_delegation", "allowed_to_delegate", "allowed_to_act"):
            continue
        key = (rel, subject)
        if key in seen:
            continue
        seen.add(key)
        if rel == "unconstrained_delegation":
            out.append(FindingDraft(
                "AD-010", f"Unconstrained Kerberos delegation on {subject}", "high", "high", POTENTIAL,
                f"The account {subject} in {domain} is trusted for unconstrained delegation.",
                impact="An attacker who compromises this account can impersonate any user to any service.",
                recommendation="Remove unconstrained delegation or replace it with resource-based constrained delegation.",
                next_steps=["Confirm the account's delegations and whether compromise is feasible within scope"],
                discriminator=subject, details={"domain": domain, "account": subject}))
        elif rel == "allowed_to_delegate":
            out.append(FindingDraft(
                "AD-011", f"Constrained Kerberos delegation on {subject}", "medium", "high", POTENTIAL,
                f"The account {subject} in {domain} is allowed to delegate to other services (S4U).",
                impact="A service allowed to delegate can be abused to impersonate users to specific services.",
                recommendation="Review and restrict the services each account may delegate to.",
                next_steps=["Map the delegated-to services and confirm exploitability"],
                discriminator=subject, details={"domain": domain, "account": subject}))
        else:
            out.append(FindingDraft(
                "AD-012", f"Resource-based constrained delegation on {subject}", "high", "high", POTENTIAL,
                f"The account {subject} in {domain} allows another principal ({obj}) to act on its behalf.",
                impact="The allowed principal can impersonate any user against this account.",
                recommendation="Review and restrict msDS-AllowedToActOnBehalfOfOtherIdentity.",
                next_steps=["Identify the allowed principal and confirm exploitability"],
                discriminator=subject, details={"domain": domain, "account": subject, "allowed": obj}))
    return out



def _acl(domain: str, rels: list[dict]) -> list[FindingDraft]:
    out: list[FindingDraft] = []
    for r in rels:
        rel, subject, obj = r["relation"], r["subject"], r["object"]
        if rel in DCSYNC_RIGHTS:
            out.append(FindingDraft(
                "AD-013", f"Principal {obj} can replicate directory credentials (DCSync)", "high", "high", POTENTIAL,
                f"The principal {obj} holds {rel.removeprefix('acl_')} over {subject} in {domain}.",
                impact="If this principal is compromised, the whole domain's credentials can be replicated.",
                recommendation="Restrict DS-Replication-Get-Changes(-All) rights to domain controllers only.",
                next_steps=["Confirm which accounts hold these rights and their sensitivity"],
                discriminator=f"dcsync:{obj}", details={"domain": domain, "principal": obj, "target": subject}))
        elif rel in _DANGEROUS_ACL:
            right = _DANGEROUS_ACL[rel]
            out.append(FindingDraft(
                "AD-014", f"{obj} holds {right} over {subject}", "medium", "high", POTENTIAL,
                f"The principal {obj} holds {right} over {subject} in {domain}.",
                impact="This right may allow takeover of the object and everything it controls.",
                recommendation=f"Remove or delegate the {right} right to the intended administrators only.",
                next_steps=["Trace what the object controls to assess the full blast radius"],
                discriminator=f"{right}:{obj}:{subject}",
                details={"domain": domain, "principal": obj, "target": subject, "right": right}))
    return out


def _trusts(domain: str, rels: list[dict]) -> list[FindingDraft]:
    out: list[FindingDraft] = []
    for r in rels:
        if r["relation"] != "trusts":
            continue
        out.append(FindingDraft(
            "AD-015", f"Domain trust from {domain} to {r['object']}", "low", "high", CONFIRMED,
            f"The domain {domain} has a trust relationship with {r['object']}.",
            impact="Trusts widen the attack surface across domain/forest boundaries.",
            recommendation="Review trust direction and type; restrict to the minimum necessary.",
            next_steps=["Enumerate the trusted domain/forest if in scope"],
            discriminator=r["object"], details={"domain": domain, "trust": r["object"]}))
    return out


def _adcs(domain: str, rels: list[dict]) -> list[FindingDraft]:
    out: list[FindingDraft] = []
    for r in rels:
        if r["relation"] != "adcs_vulnerable":
            continue
        template, esc = r["subject"], r["object"]
        out.append(FindingDraft(
            "ADCS-001", f"ADCS template {template} vulnerable to {esc}", "high", "high", CONFIRMED,
            f"The certificate template {template} in {domain} is misconfigured and exploitable via {esc}.",
            impact="An attacker who can enrol can obtain a certificate that authenticates as another identity "
                   "(potentially a domain administrator).",
            recommendation=f"Remediate the {esc} misconfiguration on {template}.",
            next_steps=[f"Review the {esc} configuration for {template}"],
            discriminator=f"{template}:{esc}", details={"domain": domain, "template": template, "esc": esc}))
    return out
