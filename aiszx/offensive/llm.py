"""Optional LLM intent proposer, constrained behind the existing validator.

The deterministic planner is the default brain. When ``offensive.llm.enabled`` is true, this module
asks a model (any OpenAI-compatible chat endpoint) to *suggest* next intents. Its JSON output is
parsed into :class:`~aiszx.offensive.models.IntentCandidate` objects and returned to the planner,
which appends them to the deterministic candidates — so every suggestion still passes the exact same
:class:`~aiszx.offensive.validator.IntentValidator` and approval gate. The model proposes; it cannot
execute, and it cannot bypass scope, the blocked-type list or the risk policy.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any

from aiszx.core.errors import AiszxError
from aiszx.offensive.models import INTENT_TYPES, Asset, IntentCandidate, Task


class LlmProposeError(AiszxError):
    pass


class LlmProposer:
    def __init__(self, config: Any) -> None:
        self.config = config

    @property
    def enabled(self) -> bool:
        return bool(self.config.enabled and self.config.model and self.config.base_url)

    def propose(self, task: Task, assets: list[Asset], phase: str) -> list[IntentCandidate]:
        if not self.enabled:
            return []
        reply = self._call(self._prompt(task, assets, phase))
        return self._parse(reply)[: max(0, self.config.max_proposals)]

    def _prompt(self, task: Task, assets: list[Asset], phase: str) -> str:
        allowed = sorted(self.config.allowed_intent_types or list(INTENT_TYPES))
        summary = ", ".join(f"{a.kind}:{a.key}" for a in assets[:40]) or "none"
        return (
            "You are proposing the next step of an authorised penetration test.\n"
            f"Goal: {task.goal}\nObjective: {task.objective}\nPhase: {phase}\n"
            f"Target: {task.target_name}\nObserved assets: {summary}\n"
            f"Allowed intent types: {', '.join(allowed)}\n"
            f"Propose up to {self.config.max_proposals} next intents as a JSON array of objects with keys "
            '"type", "target", "payload", "rationale", "confidence". '
            "Only propose actions whose preconditions are already observed; never invent credentials, "
            "hosts or URLs; keep confidence low unless the evidence is direct."
        )

    def _call(self, prompt: str) -> str:
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        body = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": "You are a cautious, scope-respecting penetration-test planner. Output only JSON."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 1000,
        }
        headers = {"Content-Type": "application/json"}
        key = os.environ.get("OPENAI_API_KEY")
        if key:
            headers["Authorization"] = f"Bearer {key}"
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise LlmProposeError(f"LLM endpoint call failed: {exc}") from exc
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmProposeError("LLM response was missing choices[0].message.content") from exc

    def _parse(self, text: str) -> list[IntentCandidate]:
        m = re.search(r"\[.*\]", text, re.S)
        if not m:
            raise LlmProposeError("LLM response contained no JSON array")
        raw = re.sub(r"^```(?:json)?|```$", "", m.group(0).strip()).strip()
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise LlmProposeError(f"LLM response was not valid JSON: {exc}") from exc
        if not isinstance(data, list):
            raise LlmProposeError("LLM response JSON was not a list")
        out: list[IntentCandidate] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            itype = str(item.get("type", "")).strip()
            target = str(item.get("target", "")).strip()
            if not itype or not target:
                continue
            payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
            confidence = str(item.get("confidence", "low")).strip() or "low"
            if confidence not in ("low", "medium", "high"):
                confidence = "low"
            out.append(IntentCandidate(
                type=itype, target=target, payload=payload, confidence=confidence,
                rationale=str(item.get("rationale", ""))[:1000], source="llm",
            ))
        return out
