"""Deterministic attack-path analysis over the AD relationship graph.

Pure functions with no I/O: build a directed "attacker can move" graph from ``ad_relationships``,
identify high-value targets, and run BFS shortest paths from owned principals. The LLM/agent is
deliberately *not* used here — graph traversal must be complete and reproducible, which is a
correctness property, not a reasoning task.
"""

from __future__ import annotations

import re

HIGH_VALUE_GROUP_RE = re.compile(
    r"domain admins|enterprise admins|schema admins|administrators|account operators|backup operators",
    re.IGNORECASE,
)
DCSYNC_RIGHTS = {"acl_getchanges", "acl_getchangesall"}


def traversal_edges(relationships: list[dict]) -> list[tuple[str, str]]:
    """Return ``(src, dst)`` edges meaning "controlling ``src`` enables control of ``dst``".

    * ``has_member`` (group -> member): membership grants the group's rights, so member -> group.
    * ``acl_*`` (resource <- principal): holding the right over a resource lets you control it,
      so principal -> resource.
    """
    edges: list[tuple[str, str]] = []
    for rel in relationships:
        relation = rel.get("relation", "")
        subject = rel.get("subject", "")
        object_ = rel.get("object", "")
        if not subject or not object_:
            continue
        if relation == "has_member":
            edges.append((object_, subject))
        elif relation.startswith("acl_"):
            edges.append((object_, subject))
    return edges


def high_value_nodes(relationships: list[dict], objects: list[dict] | None = None) -> set[str]:
    """Deterministic high-value targets: privileged groups, DCSync right-holders, unconstrained DCs."""
    names: set[str] = set()
    for rel in relationships:
        relation = rel.get("relation", "")
        if relation == "unconstrained_delegation" and rel.get("subject"):
            names.add(rel["subject"])
        if relation in DCSYNC_RIGHTS and rel.get("object"):
            names.add(rel["object"])
    for obj in (objects or []):
        if obj.get("kind") == "group" and HIGH_VALUE_GROUP_RE.search(obj.get("name", "")):
            names.add(obj["name"])
    return names


def find_paths(relationships: list[dict], owned: list[str], high_value: set[str],
               max_length: int = 6) -> list[dict]:
    """BFS shortest paths from each owned principal to each reachable high-value target."""
    adjacency: dict[str, set[str]] = {}
    for src, dst in traversal_edges(relationships):
        adjacency.setdefault(src, set()).add(dst)

    paths: list[dict] = []
    for start in owned:
        dist: dict[str, int] = {start: 0}
        prev: dict[str, str] = {}
        queue = [start]
        while queue:
            node = queue.pop(0)
            if dist[node] >= max_length:
                continue
            for nxt in adjacency.get(node, ()):
                if nxt not in dist:
                    dist[nxt] = dist[node] + 1
                    prev[nxt] = node
                    queue.append(nxt)
        for target in sorted(high_value):
            if target == start or target not in dist:
                continue
            path = [target]
            cur = target
            while cur != start:
                cur = prev[cur]
                path.append(cur)
            paths.append({"target": target, "length": len(path) - 1, "path": list(reversed(path))})
    paths.sort(key=lambda p: (p["length"], p["target"].lower()))
    return paths


def paths_section(store, engagement_id: str) -> list[str]:
    """Markdown lines describing attack paths for every domain with owned principals."""
    lines: list[str] = []
    for d in store.domains(engagement_id):
        did = d["id"]
        rels = store.relationships(did)
        owned = [o["name"] for o in store.owned(did)]
        if not owned:
            continue
        targets = high_value_nodes(rels, store.objects(did))
        lines.append(f"### Attack paths — {d['dns_domain']}")
        lines.append(f"- owned: {', '.join(owned)}")
        if not targets:
            lines.append("- no high-value targets identified in the collected graph")
        else:
            found = find_paths(rels, owned, targets)
            if not found:
                lines.append("- no path from an owned principal to a high-value target")
            for p in found:
                lines.append(f"- {p['target']} in {p['length']} hop(s): {' -> '.join(p['path'])}")
        lines.append("")
    return lines
