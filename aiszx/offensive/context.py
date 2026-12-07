"""Build a compact, structured summary of a task's exploration graph for the LLM proposer.

The deterministic planner always runs first; the LLM proposer only *suggests* extra intents. For the
model to suggest well it needs to see the graph state — what was discovered, what was done, what
failed, what findings exist — not a flat asset dump. This module renders that state compactly.
"""

from __future__ import annotations


def summarize(task, assets, intents, findings) -> str:
    by_kind: dict[str, list] = {}
    for a in assets:
        by_kind.setdefault(a.kind, []).append(a)

    lines = [
        f"Target: {task.target_name}  phase: {task.phase}  objective: {task.objective}",
        f"Goal: {task.goal}",
        "Observed assets:",
    ]
    if not by_kind:
        lines.append("  (none)")
    for kind in sorted(by_kind):
        lines.append(f"  {kind} ({len(by_kind[kind])}): {_render(kind, by_kind[kind])}")

    states: dict[str, set] = {}
    for intent in intents:
        states.setdefault(intent.type, set()).add(intent.state)
    if states:
        lines.append("Intents:")
        for intent_type in sorted(states):
            lines.append(f"  {intent_type}: {', '.join(sorted(states[intent_type]))}")

    if findings:
        fsum = ", ".join(f"{f['classification'].split('_')[0]}:{f['title'][:40]}" for f in findings[:20])
        lines.append(f"Findings ({len(findings)}): {fsum}")

    return "\n".join(lines)


def _render(kind: str, items: list) -> str:
    out = []
    for asset in items[:15]:
        value = asset.value or {}
        if kind == "endpoint":
            out.append(f"{value.get('url') or asset.key}({value.get('status')})")
        elif kind == "service":
            out.append(f"{asset.key}:{value.get('service') or ''}({value.get('product') or ''})")
        elif kind == "vulnerability":
            out.append(f"{value.get('type')}/{value.get('severity')}/{value.get('cve') or 'no-cve'}@{value.get('url')}")
        elif kind == "credential":
            out.append(f"{value.get('username')}@{value.get('host')} valid={value.get('valid')}")
        elif kind == "auth_required":
            out.append(f"{value.get('service')}:{value.get('url') or value.get('host')} ({value.get('reason')})")
        elif kind == "foothold":
            out.append(f"{value.get('vector')} confirmed={value.get('confirmed')}")
        elif kind == "hash":
            out.append(f"{value.get('kind')}:{value.get('username')}")
        elif kind == "parameter":
            out.append(f"{value.get('url')} {value.get('method')}")
        elif kind == "technology":
            out.append(value.get("name") or asset.key)
        else:
            out.append(asset.key)
    return "; ".join(out)
