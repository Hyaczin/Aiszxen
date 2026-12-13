"""Live-phase read model and the Stop control, over the existing offensive store.

The offensive subsystem already owns the mechanism: task lifecycle, a cooperative stop flag
(``request_stop`` + the runner loop's check), the exploration graph, an event log, and a
pending-approval queue. This layer only *reads* that state for the dashboard and exposes **Stop**.

What this layer deliberately does NOT do yet (gated on the approval-UX critic pass and a decision on
the background executor): approve/deny intents, or start/resume a run. Those execute intrusive
actions, so they are not wired here. ``approvals`` is a read-only, grouped, redacted view.

Everything served is passed through the secret redactor; raw tool paths and secrets never leave.
"""

from __future__ import annotations

import json
import threading
from typing import Any

from aiszx.app import AppContext
from aiszx.core.errors import AiszxError
from aiszx.dashboard.runmanager import RunManager
from aiszx.offensive.models import ACTIVE_TASK_STATES, PENDING_APPROVAL, TERMINAL_TASK_STATES
from aiszx.offensive.runner import OffensiveRunner
from aiszx.offensive.store import OffensiveStore
from aiszx.reporting.redact import Redactor

_MODES = ("assisted", "semi_auto", "auto")

# Approval steps and grouping caps, from the accepted risk mapping (round 2). Never grouped above
# the cap; intrusive/destructive/unknown are never grouped (cap 1).
_STEPS = {"passive": 1, "active_safe": 1, "active_noisy": 2, "intrusive": 2, "destructive": 3}
_GROUP_CAP = {"passive": 20, "active_safe": 20, "active_noisy": 10}


def _steps(risk: str) -> int:
    return _STEPS.get(risk, 3)  # unknown/missing risk -> most careful


def _cap(risk: str) -> int:
    return _GROUP_CAP.get(risk, 1)  # intrusive/destructive/unknown never grouped


class LiveNotFound(AiszxError):
    """Requested task does not exist."""


class LiveConflict(AiszxError):
    """The task is not in a state that allows this action."""


class LiveService:
    def __init__(self, app: AppContext, *, runs: RunManager | None = None,
                 lock: "threading.Lock | None" = None) -> None:
        self.app = app
        # Shared with DashboardService when both serve over one connection (see its note).
        self._lock = lock or threading.Lock()
        self._redactor = Redactor()
        self._runs = runs or RunManager(app.config.data_dir, app.config.user_config_dir)

    # -- helpers ------------------------------------------------------------
    @property
    def _store(self) -> OffensiveStore:
        return OffensiveStore(self.app.db, self.app.config.data_dir)

    def _r(self, value: Any) -> Any:
        return self._redactor.value(value)

    def _task_or_404(self, store: OffensiveStore, task_id: str):
        task = store.get_task(task_id)
        if task is None:
            raise LiveNotFound(f"no offensive task {task_id!r}")
        return task

    def _target_id(self, engagement: str | None, target: str | None) -> str | None:
        if not engagement or not target:
            return None
        eng = self.app.engagements().find(engagement)
        if eng is None:
            return None
        t = self.app.targets().find(eng, target)
        return t.id if t else None

    @staticmethod
    def _task_summary(task) -> dict[str, Any]:
        return {"task_id": task.id, "target": task.target_name, "goal": task.goal, "objective": task.objective,
                "mode": task.mode, "phase": task.phase, "status": task.status,
                "stop_requested": task.stop_requested, "stop_reason": task.stop_reason,
                "started_at": task.started_at, "ended_at": task.ended_at, "stats": task.stats,
                "active": task.status in ACTIVE_TASK_STATES}

    # -- endpoints ----------------------------------------------------------
    def tasks(self, engagement: str | None = None, target: str | None = None) -> dict[str, Any]:
        with self._lock:
            store = self._store
            target_id = self._target_id(engagement, target)
            rows = store.list_tasks(target_id=target_id)
            return {"tasks": [self._task_summary(t) for t in rows]}

    def state(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            store = self._store
            task = self._task_or_404(store, task_id)
            graph = store.graph(task_id)
            pending = store.pending_approvals(task_id)
            last_event = self.app.db.query_one(
                "SELECT MAX(id) AS m FROM offensive_events WHERE task_id = ?", (task_id,))
            return {
                **self._task_summary(task),
                "plan": task.plan.to_dict(),
                "pending_approvals": len(pending),
                "graph_counts": {"nodes": len(graph["nodes"]), "edges": len(graph["edges"])},
                "last_event_id": (last_event["m"] if last_event else None) or 0,
            }

    def events(self, task_id: str, after: int = 0, limit: int = 200) -> dict[str, Any]:
        with self._lock:
            store = self._store
            self._task_or_404(store, task_id)
            limit = max(1, min(int(limit), 500))
            rows = self.app.db.query(
                "SELECT id, ts, level, event, message, intent_id, context_json FROM offensive_events"
                " WHERE task_id = ? AND id > ? ORDER BY id LIMIT ?", (task_id, int(after), limit))
            items = [{"id": r["id"], "ts": r["ts"], "level": r["level"], "event": r["event"],
                      "message": self._redactor.text(r["message"] or ""),
                      "intent_id": r["intent_id"],
                      "context": self._r(json.loads(r["context_json"] or "{}"))} for r in rows]
            cursor = items[-1]["id"] if items else int(after)
            return {"events": items, "cursor": cursor}

    def graph(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            store = self._store
            self._task_or_404(store, task_id)
            g = store.graph(task_id)
            nodes = [{"id": n.get("id"), "kind": n.get("kind"), "ref_id": n.get("ref_id"),
                      "label": self._redactor.text(n.get("label") or ""), "state": n.get("state"),
                      "payload": self._r(n.get("payload", {}))} for n in g["nodes"]]
            edges = [{"src": e.get("src"), "dst": e.get("dst"), "relation": e.get("relation"),
                      "meta": self._r(e.get("meta", {}))} for e in g["edges"]]
            return {"nodes": nodes, "edges": edges}

    def approvals(self, task_id: str) -> dict[str, Any]:
        """Read-only, grouped, redacted view of pending approvals. Deciding is not wired here."""
        with self._lock:
            store = self._store
            self._task_or_404(store, task_id)
            pending = store.pending_approvals(task_id)
            groups: dict[tuple, list] = {}
            for i in pending:
                # Group on the TRUE payload (same type + risk + matching parameters), not on anything
                # redacted. Grouping identity is computed here; redaction happens only on display below.
                key = (i.type, i.risk, json.dumps(i.payload, sort_keys=True, default=str))
                groups.setdefault(key, []).append(i)
            out = []
            for (itype, risk, _payload_key), members in groups.items():
                cap = _cap(risk)
                for chunk_start in range(0, len(members), cap):
                    chunk = members[chunk_start:chunk_start + cap]
                    out.append({
                        "type": itype, "risk": risk, "steps_to_approve": _steps(risk),
                        "groupable": cap > 1, "count": len(chunk),
                        "members": [{"intent_id": m.id, "target": self._redactor.text(m.target),
                                     "confidence": m.confidence, "rationale": self._redactor.text(m.rationale or ""),
                                     "payload": self._r(m.payload)} for m in chunk],
                    })
            out.sort(key=lambda g: (-_steps(g["risk"]), g["type"]))
            return {"groups": out, "pending_total": len(pending),
                    "note": "Read-only in this phase. Approving/denying and running are not wired yet."}

    def stop(self, task_id: str, reason: str, actor: str) -> dict[str, Any]:
        with self._lock:
            store = self._store
            task = self._task_or_404(store, task_id)
            if task.status in TERMINAL_TASK_STATES:
                raise LiveConflict(f"task {task_id} is already {task.status}")
            store.request_stop(task_id, reason or f"stop requested via dashboard by {actor}")
            return {"task_id": task_id, "stop_requested": True,
                    "reason": reason or f"stop requested via dashboard by {actor}",
                    "status": "stopping"}

    # -- execution (gated: these run intrusive actions) ---------------------
    def start(self, engagement: str, target: str, *, goal: str, objective: str = "web",
              mode: str = "assisted") -> dict[str, Any]:
        if mode not in _MODES:
            raise LiveConflict(f"mode must be one of {', '.join(_MODES)}")
        with self._lock:
            try:
                runner = OffensiveRunner(self.app, approve=None)
                task = runner.create_task(engagement, target, goal=goal, objective=objective, mode=mode)
            except AiszxError as exc:  # scope / validity / authorisation refusal is a client error
                raise LiveConflict(str(exc)) from exc
            self._runs.start(task.id)
            return {"task_id": task.id, "status": "running", "mode": mode}

    def resume(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            store = self._store
            task = self._task_or_404(store, task_id)
            if task.status in TERMINAL_TASK_STATES:
                raise LiveConflict(f"task {task_id} is {task.status}")
            if task.stop_requested:
                raise LiveConflict(f"task {task_id} is stopping")
            if self._runs.is_running(task_id):
                raise LiveConflict(f"task {task_id} is already running")
            self._runs.start(task_id)
            return {"task_id": task_id, "status": "running"}

    def decide(self, task_id: str, intent_ids: list[str], decision: str, actor: str,
               note: str | None = None) -> dict[str, Any]:
        if decision not in ("approved", "denied"):
            raise LiveConflict("decision must be 'approved' or 'denied'")
        if not intent_ids:
            raise LiveConflict("no intent ids given")
        with self._lock:
            store = self._store
            task = self._task_or_404(store, task_id)
            if task.status in TERMINAL_TASK_STATES:
                raise LiveConflict(f"task {task_id} is {task.status}")
            if task.stop_requested:
                raise LiveConflict("the task is stopping; it refuses new approvals")
            if self._runs.is_running(task_id):
                raise LiveConflict("a run is in progress; decide when it is waiting for approval")

            intents = []
            for iid in intent_ids:
                intent = store.get_intent(iid)
                if intent is None or intent.task_id != task_id:
                    raise LiveNotFound(f"intent {iid!r} not found on task {task_id}")
                if intent.state != PENDING_APPROVAL:
                    raise LiveConflict(f"intent {iid} is {intent.state}, not awaiting a decision")
                intents.append(intent)

            if len(intents) > 1:  # a group: enforce the accepted caps on the true values
                types = {i.type for i in intents}
                risks = {i.risk for i in intents}
                if len(types) != 1 or len(risks) != 1:
                    raise LiveConflict("a group must share one type and one risk level")
                risk = next(iter(risks))
                if _cap(risk) <= 1:
                    raise LiveConflict(f"{risk} actions are never grouped")
                if len(intents) > _cap(risk):
                    raise LiveConflict(f"group of {len(intents)} exceeds the cap of {_cap(risk)} for {risk}")

            for intent in intents:
                store.decide(task_id, intent.id, decision, actor, note)

            resumed = False
            if decision == "approved":
                self._runs.start(task_id)  # execute the approved intents
                resumed = True
            return {"task_id": task_id, "decided": len(intents), "decision": decision, "resumed": resumed}
