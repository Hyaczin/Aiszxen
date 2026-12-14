"""Bridge the read-only AD graph to the offensive planner's capability landscape.

Deterministic: maps observed AD edges to the gated follow-up intent each enables, and derives an
owned set from confirmed offensive credential/hash assets. The planner (or LLM navigator) can
consume these to propose the corresponding off-by-default intent; the validator still gates every
proposal, and blocked techniques have no intent so they cannot be proposed at all.
"""

from __future__ import annotations

import json

DCSYNC_RIGHTS = {"acl_getchanges", "acl_getchangesall"}

#: relation -> (intent type, gate switch). ``None`` means the follow-up has no adapter yet.
_FOLLOWUP: dict[str, tuple[str | None, str | None]] = {
    "acl_getchanges": ("dcsync", "allow_dcsync"),
    "acl_getchangesall": ("dcsync", "allow_dcsync"),
    "adcs_vulnerable": ("adcs_enrol", "allow_adcs_enrolment"),
    "unconstrained_delegation": (None, None),
    "allowed_to_delegate": (None, None),
    "allowed_to_act": (None, None),
    "acl_genericall": (None, None),
    "acl_writedacl": (None, None),
    "acl_writeowner": (None, None),
    "trusts": (None, None),
}


def followup_candidates(store, engagement_id: str) -> list[dict]:
    """Map observed AD edges to the gated follow-up (or a blocked note) each enables."""
    out: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for d in store.domains(engagement_id):
        for r in store.relationships(d["id"]):
            rel = r["relation"]
            if rel not in _FOLLOWUP:
                continue
            key = (rel, r["subject"], r["object"])
            if key in seen:
                continue
            seen.add(key)
            intent, gate = _FOLLOWUP[rel]
            item = {
                "domain": d["dns_domain"], "relation": rel,
                "subject": r["subject"], "object": r["object"],
                "intent": intent, "gate": gate,
            }
            if intent is None:
                item["note"] = "no automated adapter yet (blocked by the AD safety design)"
            out.append(item)
    return out


def owned_from_offensive(db, engagement_id: str) -> set[str]:
    """Principal names from confirmed offensive credential/hash assets in this engagement."""
    names: set[str] = set()
    rows = db.query(
        "SELECT a.kind, a.value_json FROM offensive_assets a"
        " JOIN offensive_tasks t ON t.id = a.task_id"
        " WHERE t.engagement_id = ? AND a.kind IN ('credential', 'hash')",
        (engagement_id,))
    for row in rows:
        try:
            value = json.loads(row["value_json"])
        except (TypeError, ValueError):
            continue
        if not isinstance(value, dict):
            continue
        username = value.get("username")
        if not username:
            continue
        if row["kind"] == "hash" or value.get("valid"):
            names.add(username)
    return names
