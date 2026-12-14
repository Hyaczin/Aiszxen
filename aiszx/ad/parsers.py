"""Parsers for AD enumeration tool output (read-only, structured into the domain model).

These turn raw tool output into the dicts :mod:`aiszx.ad.inventory` ingests. They are pure
(no I/O) and defensive: malformed or unexpected output yields empty results rather than errors.
"""

from __future__ import annotations

import re


def _first(entry: dict, attr: str):
    vals = entry.get(attr)
    return vals[0] if vals else None


def objects_from_ldif(entries: list[dict]) -> list[dict]:
    """Classify LDIF entries (as returned by ``_svc.parse_ldif``) into directory objects.

    Returns ``[{"kind", "name", "sam_account", "upn", "sid", "description"}]``. ``kind`` is one of
    ``user | group | computer | other``.
    """
    out: list[dict] = []
    for e in entries:
        ocs = {str(c).lower() for c in e.get("objectClass", [])}
        sam = _first(e, "sAMAccountName") or _first(e, "cn") or ""
        if "computer" in ocs or sam.endswith("$"):
            kind = "computer"
        elif "group" in ocs:
            kind = "group"
        elif "user" in ocs or sam:
            kind = "user"
        else:
            kind = "other"
        if not sam:
            continue
        out.append({
            "kind": kind,
            "name": sam,
            "sam_account": _first(e, "sAMAccountName"),
            "upn": _first(e, "userPrincipalName"),
            "sid": None,
            "description": _first(e, "description"),
        })
    return out


def _bloodhound_kind(item: dict, props: dict) -> str:
    label = str(item.get("label") or "").lower()
    if "computer" in label:
        return "computer"
    if "group" in label:
        return "group"
    if "domain" in label or "gpo" in label or "ou" in label or "container" in label:
        return "other"
    if "user" in label:
        return "user"
    return "computer" if str(props.get("samaccountname") or "").endswith("$") else "user"


def _bloodhound_items(data) -> list[dict]:
    """Raw BloodHound object dicts, across the supported per-file/combined shapes."""
    lists: list[list] = []
    if isinstance(data, dict):
        for key in ("data", "users", "computers", "groups", "domains"):
            value = data.get(key)
            if isinstance(value, list):
                lists.append(value)
    elif isinstance(data, list):
        lists.append(data)
    return [item for lst in lists for item in lst if isinstance(item, dict)]


def bloodhound_to_inventory(data) -> list[dict]:
    """Best-effort parse of a BloodHound.py collection into directory objects.

    Accepts either per-file shape (``{"data": [...], "meta": {...}}``) or a combined object with
    ``users``/``computers``/``groups``/``domains`` lists. Relationships (memberships/trusts) are
    handled separately by :func:`bloodhound_relationships`.
    """
    objects: list[dict] = []
    for item in _bloodhound_items(data):
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        oid = item.get("ObjectIdentifier") or ""
        kind = _bloodhound_kind(item, props)
        name = (props.get("displayname") or props.get("name")) if kind == "other" else props.get("name")
        name = name or item.get("name") or ""
        if not name:
            continue
        objects.append({
            "kind": kind,
            "name": str(name),
            "sam_account": props.get("samaccountname"),
            "upn": props.get("userprincipalname"),
            "sid": oid or props.get("domainsid"),
            "description": props.get("description"),
        })
    return objects


def bloodhound_relationships(data) -> list[dict]:
    """Extract ``(subject, relation, object)`` membership triples from a BloodHound collection.

    Group ``Members`` are SIDs, so a SID -> name map is built across the whole collection first.
    """
    items = _bloodhound_items(data)
    sid_to_name: dict[str, str] = {}
    for item in items:
        oid = item.get("ObjectIdentifier") or ""
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        name = props.get("name") or item.get("name") or ""
        if oid and name:
            sid_to_name[oid] = str(name)
    rels: list[dict] = []
    for item in items:
        oid = item.get("ObjectIdentifier") or ""
        subject = sid_to_name.get(oid, oid) or ""
        members = item.get("Members")
        if isinstance(members, list):
            for m in members:
                if isinstance(m, dict):
                    msid = m.get("ObjectIdentifier") or ""
                    if msid:
                        rels.append({"subject": subject, "relation": "has_member",
                                     "object": sid_to_name.get(msid, msid)})
    return rels


def bloodhound_trusts(data) -> list[dict]:
    """Extract domain/forest trust relationships from a BloodHound collection (domain objects)."""
    out: list[dict] = []
    for item in _bloodhound_items(data):
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        name = props.get("name") or item.get("name") or ""
        for t in (item.get("Trusts") or props.get("trusts") or []):
            if not isinstance(t, dict):
                continue
            target = t.get("TargetDomainSid") or t.get("targetDomainSid") or ""
            if not target:
                continue
            direction = t.get("TrustDirection") or t.get("trustDirection") or ""
            ttype = t.get("TrustType") or t.get("trustType") or ""
            out.append({"subject": str(name), "relation": "trusts",
                        "object": f"{target} ({direction} {ttype})".strip()})
    return out


def bloodhound_delegation(data) -> list[dict]:
    """Extract Kerberos delegation relationships (unconstrained / constrained / RBCD).

    Reads the object properties BloodHound.py collects: ``unconstraineddelegation`` (flag),
    ``allowedtodelegate`` (constrained, list of SIDs) and ``allowedtoact`` (RBCD, list of SIDs).
    """
    out: list[dict] = []
    for item in _bloodhound_items(data):
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        name = props.get("name") or item.get("name") or ""
        if not name:
            continue
        if props.get("unconstraineddelegation") in (True, "true", "True", 1):
            out.append({"subject": str(name), "relation": "unconstrained_delegation", "object": ""})
        for sid in (props.get("allowedtodelegate") or []):
            if sid:
                out.append({"subject": str(name), "relation": "allowed_to_delegate", "object": str(sid)})
        for sid in (props.get("allowedtoact") or props.get("allowedtoactonbehalfofotheridentity") or []):
            if sid:
                out.append({"subject": str(name), "relation": "allowed_to_act", "object": str(sid)})
    return out


def _normalize_right(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "_", str(name or "")).strip("_").lower() or "unknown"


def bloodhound_acls(data) -> list[dict]:
    """Extract ACL/ACE relationships (which principal holds which right over an object).

    Each object's ``Aces`` array yields ``(subject=object, relation=acl_<right>, object=principal)``
    triples; principal SIDs are resolved to names where a SID -> name map exists in the collection.
    """
    items = _bloodhound_items(data)
    sid_to_name: dict[str, str] = {}
    for item in items:
        oid = item.get("ObjectIdentifier") or ""
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        name = props.get("name") or item.get("name") or ""
        if oid and name:
            sid_to_name[oid] = str(name)
    out: list[dict] = []
    for item in items:
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        name = props.get("name") or item.get("name") or ""
        if not name:
            continue
        for ace in (item.get("Aces") or item.get("ACL") or []):
            if not isinstance(ace, dict):
                continue
            sid = ace.get("PrincipalSID") or ace.get("PrincipalSid") or ace.get("principal") or ""
            right = ace.get("RightName") or ace.get("ActiveDirectoryRights") or ""
            if not sid or not right:
                continue
            principal = sid_to_name.get(sid, sid)
            ptype = ace.get("PrincipalType") or ""
            obj = str(principal) + (f" ({ptype})" if ptype else "")
            out.append({"subject": str(name), "relation": f"acl_{_normalize_right(right)}",
                        "object": obj})
    return out


def bloodhound_gpo_links(data) -> list[dict]:
    """Extract GPO link relationships (container/OU -> GPO) from a BloodHound collection."""
    items = _bloodhound_items(data)
    guid_to_name: dict[str, str] = {}
    for item in items:
        label = str(item.get("label") or "").lower()
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        if "gpo" in label:
            guid = props.get("name") or item.get("ObjectIdentifier") or ""
            display = props.get("displayname") or props.get("name") or ""
            if guid:
                guid_to_name[str(guid)] = str(display)
    out: list[dict] = []
    for item in items:
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        name = props.get("name") or item.get("name") or ""
        if not name:
            continue
        for link in (item.get("Links") or []):
            if not isinstance(link, dict):
                continue
            guid = link.get("GUID") or link.get("Guid") or link.get("GpoId") or ""
            if not guid:
                continue
            out.append({"subject": str(name), "relation": "linked_to",
                        "object": guid_to_name.get(str(guid), str(guid))})
    return out


def _split_dn(dn: str) -> list[str]:
    """Split a distinguished name into RDN components, honouring ``\\,`` escapes."""
    parts: list[str] = []
    buf: list[str] = []
    i = 0
    while i < len(dn):
        ch = dn[i]
        if ch == "\\" and i + 1 < len(dn):
            buf.append(dn[i:i + 2])
            i += 2
            continue
        if ch == ",":
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _dn_value(rdn: str) -> str:
    return rdn.split("=", 1)[1].strip() if "=" in rdn else rdn.strip()


def bloodhound_containers(data) -> list[dict]:
    """Derive container hierarchy (``contains`` edges) from object distinguished names.

    Each object's ``distinguishedname`` encodes its parent container; when the parent is itself a
    collected object its name is used, otherwise the parent RDN value.
    """
    items = _bloodhound_items(data)
    dn_to_name: dict[str, str] = {}
    entries: list[tuple[str, str]] = []
    for item in items:
        props = item.get("Properties") if isinstance(item.get("Properties"), dict) else {}
        dn = props.get("distinguishedname") or props.get("dn") or item.get("distinguishedname") or ""
        name = props.get("name") or item.get("name") or ""
        if dn and name:
            dn_to_name[dn.lower()] = str(name)
            entries.append((str(dn), str(name)))
    out: list[dict] = []
    for dn, name in entries:
        parts = _split_dn(dn)
        if len(parts) < 2:
            continue
        parent_dn = ",".join(parts[1:])
        parent = dn_to_name.get(parent_dn.lower(), _dn_value(parts[1]))
        out.append({"subject": parent, "relation": "contains", "object": name})
    return out


_TRUST_DOMAIN = re.compile(r"\b(?:[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}\b")


def parse_bloodyad_trusts(text: str) -> list[str]:
    """Best-effort extraction of trust domain names from ``bloodyAD get trusts`` output.

    bloodyAD's text output varies by version, so this records only the domain-like tokens it finds.
    Returns a deduplicated, lowercase list of trust domain names (the queried domain is excluded by
    the caller).
    """
    found: list[str] = []
    for token in _TRUST_DOMAIN.findall(text or ""):
        token = token.strip(".").lower()
        if token and token not in found:
            found.append(token)
    return found


def certipy_templates(text: str) -> list[dict]:
    """Heuristic extract of ``certipy find`` vulnerability markers (ESC1-8), best-effort."""
    found: list[dict] = []
    seen: set[str] = set()
    for esc in re.findall(r"\bESC([1-8])\b", text, re.I):
        esc_id = f"ESC{esc}"
        if esc_id not in seen:
            seen.add(esc_id)
            found.append({"template": None, "esc": esc_id})
    return found
