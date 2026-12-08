"""Build a compact, structured summary of a task's exploration graph for the LLM navigator.

The deterministic planner always runs first; the LLM navigator composes the same intents into a path
toward the active subgoal. For that it needs to see the plan, the tool catalog (what each intent
produces), the graph state, and what was recently tried — not a flat asset dump.
"""

from __future__ import annotations

from aiszx.offensive.catalog import tool_catalog


def summarize(task, assets, intents, findings) -> str:
    by_kind: dict[str, list] = {}
    for a in assets:
        by_kind.setdefault(a.kind, []).append(a)

    lines = [
        f"Target: {task.target_name}  phase: {task.phase}  objective: {task.objective}",
        f"Goal: {task.goal}",
    ]
    plan = getattr(task, "plan", None)
    if plan is not None and plan.subgoals:
        lines.append("Plan (the active subgoal is marked *):")
        for s in plan.subgoals:
            marker = "*" if s.id == plan.current else " "
            lines.append(f"  {marker} [{s.status}] {s.label}")
    lines.append("Available intent types (phase, risk; produces):")
    for t in tool_catalog():
        produces = ", ".join(t["produces"]) or "-"
        lines.append(f"  {t['type']} ({t['phase']}, {t['risk']}): {t['description'][:64]} -> {produces}")
    lines.append("Observed assets:")
    if not by_kind:
        lines.append("  (none)")
    for kind in sorted(by_kind):
        lines.append(f"  {kind} ({len(by_kind[kind])}): {_render(kind, by_kind[kind])}")

    recent = intents[-15:]
    if recent:
        lines.append("Recent intents:")
        for intent in recent:
            summary = (intent.result or {}).get("summary") or ""
            lines.append(f"  {intent.type} {intent.target} [{intent.state}] {summary[:80]}")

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

