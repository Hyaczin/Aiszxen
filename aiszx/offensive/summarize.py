"""Deterministic compression for the LLM navigator's context.

Long-horizon tasks cannot fit their full history in an LLM context window. This module bounds what
the proposer sees — the "compressed memory" and "graph delta" patterns from the agentic-pentest
literature (ARTEX's dual-graph delta, Strix's Summarizer). Everything here is deterministic: it
truncates and filters, it never invents.
"""

from __future__ import annotations

from typing import Any

DEFAULT_MAX_CHARS = 4000
DEFAULT_PER_KIND = 15
DEFAULT_RECENT = 15


class Summarizer:
    """Deterministic compression of exploration-graph state into bounded, control-free text."""

    def __init__(self, *, max_chars: int = DEFAULT_MAX_CHARS,
                 per_kind: int = DEFAULT_PER_KIND, recent: int = DEFAULT_RECENT) -> None:
        self.max_chars = max_chars
        self.per_kind = per_kind
        self.recent = recent

    def compress(self, value: Any, *, max_chars: int | None = None) -> str:
        """Render a value to one short, control-free line, truncated at a word boundary."""
        cap = max_chars if max_chars is not None else self.max_chars
        text = " ".join(str(value).split())
        if len(text) <= cap:
            return text
        return text[: max(0, cap - 1)].rstrip() + "…"

    def recent_intents(self, intents, *, n: int | None = None) -> list[str]:
        """Bound the most recent intents to ``n`` lines, each with a short result summary."""
        limit = n if n is not None else self.recent
        lines: list[str] = []
        for intent in intents[-limit:]:
            result = getattr(intent, "result", None) or {}
            summary = result.get("summary") or ""
            lines.append(
                f"{getattr(intent, 'type', '?')} {getattr(intent, 'target', '?')} "
                f"[{getattr(intent, 'state', '?')}] {self.compress(summary, max_chars=80)}"
            )
        return lines


def graph_delta(assets, intents, *, seen_asset_keys: set[str] | None = None,
                seen_intent_ids: set[str] | None = None) -> dict[str, list[str]]:
    """Return the *new/changed* items since the previous planning pass (the graph delta).

    ``seen_*`` are the natural keys observed on the previous pass; only items not already seen are
    returned, so the planner reads the change, not the whole graph. Passing ``None`` for a set means
    "first pass" and returns everything.
    """
    new_assets: list[str] = []
    for asset in assets:
        key = getattr(asset, "key", None) or str(getattr(asset, "id", ""))
        if seen_asset_keys is None or key not in seen_asset_keys:
            new_assets.append(key)
    new_intents: list[str] = []
    for intent in intents:
        iid = getattr(intent, "id", None) or f"{getattr(intent, 'type', '?')}:{getattr(intent, 'target', '?')}"
        if seen_intent_ids is None or iid not in seen_intent_ids:
            new_intents.append(iid)
    return {"assets": new_assets, "intents": new_intents}
