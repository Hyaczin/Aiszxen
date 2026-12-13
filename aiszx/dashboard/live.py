"""Live-phase read model, approval decisions and the Stop control, over the offensive store.

The offensive subsystem already owns the mechanism: task lifecycle, a cooperative stop flag
(``request_stop`` + the runner loop's check), the exploration graph, an event log, and a
pending-approval queue. This layer reads that state for the dashboard and drives the operator's
controls: start/resume a run (the runner executes with the approval gate on), decide pending
approvals under the accepted risk mapping, and Stop.

Everything served is passed through the secret redactor; raw tool paths and secrets never leave.
Grouping identity is computed on the TRUE payload, never on redacted text, and a grouped decide
re-checks that the whole group shares one type, one risk AND one payload before recording anything.
"""

from __future__ import annotations

import json
import shlex
import threading
from typing import Any
from urllib.parse import urlparse

from aiszx.app import AppContext
from aiszx.core.errors import AiszxError
from aiszx.core.timeutil import iso
from aiszx.dashboard.runmanager import RunManager
from aiszx.dashboard.service import scope_state
from aiszx.offensive.models import (
    ACTIVE_TASK_STATES, CREATED, INTENT_TYPES, PENDING_APPROVAL, STOPPED, TERMINAL_TASK_STATES,
    WAITING_APPROVAL,
)
from aiszx.offensive.runner import OffensiveRunner
from aiszx.offensive.store import OffensiveStore
from aiszx.reporting.redact import Redactor
from aiszx.targets.identity import normalise_target

_MODES = ("assisted", "semi_auto", "auto")

# Risks the engine ALWAYS gates for human approval, in every mode, whatever the config says. This
# mirrors the hard floor in aiszx.offensive.validator.approval_required (`if spec.risk in
# ("intrusive","destructive"): return True`), which runs before the per-mode config check — so
# auto_gated_risks being empty never lets these run unattended. Pinned by a test against the engine.
ALWAYS_GATED_RISKS = ("intrusive", "destructive")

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

    def _task_engagement(self, task):
        engs = {e.id: e for e in self.app.engagements().list(include_archived=True)}
        return engs.get(task.engagement_id)

    def _task_scope(self, task) -> str:
        """Scope tri-state of the engagement target the run is bound to. create_task already enforced
        in-scope + authorisation, so this is normally in_scope; it turns out_of_scope/undecided only if
        the engagement's scope changed since. This is the JOB's scope (see per-action scope below)."""
        eng = self._task_engagement(task)
        if eng is None:
            return "undecided"
        tm = self.app.targets()
        target = next((t for t in tm.list(eng, include_archived=True) if t.id == task.target_id), None)
        if target is None:
            return "undecided"
        return scope_state(tm, target)

    @staticmethod
    def _host_of(raw: str) -> str:
        """Extract the host from an action target that may be a bare host, host:port, [ipv6]:port or a
        URL. Pure string/urlparse work — never DNS."""
        r = (raw or "").strip()
        if "://" in r:
            return urlparse(r).hostname or ""
        if r.startswith("["):
            end = r.find("]")
            return r[1:end] if end >= 0 else r
        if r.count(":") == 1:
            host, port = r.rsplit(":", 1)
            if port.isdigit():
                return host
        return r

    def _action_scope(self, policy, raw: str) -> str:
        """Scope of ONE action's own target (G21), evaluated against the engagement's scope policy so an
        action aimed at a different/unregistered host is not shown as in_scope. No DNS: IPs are matched
        directly; hostnames are matched against hostname rules only, so an unresolved host is not blindly
        trusted. parse failure or no decision -> undecided (the client offers Deny only)."""
        host = self._host_of(raw)
        if not host:
            return "undecided"
        try:
            identity = normalise_target(host)
            if identity.is_ip:
                return "in_scope" if policy.address_allowed(identity.canonical) else "out_of_scope"
            return "in_scope" if policy.evaluate(identity).in_scope else "out_of_scope"
        except Exception:
            return "undecided"

    def _approval_policy(self) -> dict[str, Any]:
        """What runs without asking, read from config so the UI can show it (frontend Q4/G26). The rule
        (see validator.approval_required): intrusive & destructive are ALWAYS gated first (hard floor,
        every mode) — this is `always_gated_risks`; THEN assisted -> all gated when 'all'; semi_auto ->
        risks in semi_auto_gated_risks stay gated; auto -> risks in auto_gated_risks stay gated. So the
        effective gated set for a mode is always_gated_risks ∪ that mode's list, and auto_gated_risks
        being empty never lets intrusive/destructive run unattended. Compute 'runs without asking' as
        the risks NOT in the effective set."""
        off = self.app.config.offensive
        return {"always_gated_risks": list(ALWAYS_GATED_RISKS),
                "assisted": off.approval_assisted,
                "semi_auto_gated_risks": list(off.approval_semi_auto_risks),
                "auto_gated_risks": list(off.approval_auto_risks)}

    def _task_summary(self, task) -> dict[str, Any]:
        return {"task_id": task.id, "target": task.target_name, "goal": task.goal, "objective": task.objective,
                "mode": task.mode, "phase": task.phase, "status": task.status, "scope": self._task_scope(task),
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
            running = self.app.db.query_one(
                "SELECT COUNT(*) AS n FROM offensive_intents WHERE task_id = ? AND state = 'running'", (task_id,))
            return {
                **self._task_summary(task),
                "plan": task.plan.to_dict(),
                "pending_approvals": len(pending),
                "running_intents": (running["n"] if running else 0) or 0,
                "approval_policy": self._approval_policy(),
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

    def console(self, task_id: str, after: int = 0, limit: int = 200) -> dict[str, Any]:
        """The live run as terminal lines — the same verbose narration the CLI prints, plus the exact
        (already-redacted) command of each attempt, so the browser console shows what is being run.

        Pure read + format over ``offensive_events``; no engine change. Cursor-polled like ``events``:
        a line's ``id`` is its source event's id (an attempt yields two lines sharing that id), and the
        returned ``cursor`` is the last event id, so ``after=cursor`` never re-sends a seen line.
        """
        with self._lock:
            store = self._store
            self._task_or_404(store, task_id)
            limit = max(1, min(int(limit), 500))
            rows = self.app.db.query(
                "SELECT id, ts, level, event, message, context_json FROM offensive_events"
                " WHERE task_id = ? AND id > ? ORDER BY id LIMIT ?", (task_id, int(after), limit))
            lines: list[dict[str, Any]] = []
            last_id = int(after)
            for r in rows:
                last_id = r["id"]
                lines.extend(self._console_lines(r))
            return {"lines": lines, "cursor": last_id}

    def _console_lines(self, row: Any) -> list[dict[str, Any]]:
        """Map one event row to zero or more redacted terminal lines. Narration (``progress``),
        approvals and lifecycle become one line each; an attempt becomes a ``$`` command line and a
        ``->`` result line. Precondition/intent-state events are dropped as console noise (they are
        already narrated by ``progress`` and shown structurally in the graph/approvals views)."""
        eid, ts, event = row["id"], row["ts"], row["event"]
        ctx = json.loads(row["context_json"] or "{}")
        msg = self._redactor.text(row["message"] or "")

        def line(stream: str, text: str) -> dict[str, Any]:
            return {"id": eid, "ts": ts, "stream": stream, "text": text}

        if event == "progress":
            return [line("log", msg)]
        if event == "task.created":
            return [line("system", f"· {msg}" if msg else "· task created")]
        if event == "task.stop_requested":
            return [line("system", f"■ stop requested{(': ' + msg) if msg else ''}")]
        if event in ("approval.approved", "approval.denied"):
            decision = "approved" if event.endswith("approved") else "denied"
            who = str(ctx.get("decided_by") or "operator")
            return [line("log", f"[{decision}] {msg} (by {who})")]
        if event == "intent.attempt":
            out: list[dict[str, Any]] = []
            command = ctx.get("command")
            if isinstance(command, list) and command:
                shown = self._redactor.text(shlex.join(str(c) for c in command))
                out.append(line("cmd", f"$ {shown}"))
            status = str(ctx.get("status") or "")
            exit_code, dur = ctx.get("exit_code"), ctx.get("duration_s")
            bits = [b for b in (
                status or None,
                None if exit_code is None else f"exit {exit_code}",
                None if dur is None else f"{float(dur):.1f}s",
            ) if b]
            detail = ("  " + "  ".join(bits)) if bits else ""
            out.append(line("result", f"->{detail}" + (f"  {msg}" if msg and msg != status else "")))
            return out
        return []  # preconditions, intent.<state>, and anything else: not shown in the console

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

    @staticmethod
    def _effect(itype: str) -> str:
        spec = INTENT_TYPES.get(itype)
        return spec.description if spec else ""

    def approvals(self, task_id: str) -> dict[str, Any]:
        """Grouped, redacted view of pending approvals. Each member carries the scope of its OWN action
        target (G21) — an action aimed at a different/unregistered host is not shown as in_scope — plus
        the action's `effect` (what the action type does), so the client never re-derives either."""
        with self._lock:
            store = self._store
            task = self._task_or_404(store, task_id)
            job_scope = self._task_scope(task)
            eng = self._task_engagement(task)
            policy = self.app.scope().policy(eng) if eng is not None else None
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
                        "effect": self._effect(itype), "groupable": cap > 1, "count": len(chunk),
                        "members": [{"intent_id": m.id, "target": self._redactor.text(m.target),
                                     "scope": self._action_scope(policy, m.target) if policy else "undecided",
                                     "confidence": m.confidence, "rationale": self._redactor.text(m.rationale or ""),
                                     "payload": self._r(m.payload)} for m in chunk],
                    })
            out.sort(key=lambda g: (-_steps(g["risk"]), g["type"]))
            return {"groups": out, "pending_total": len(pending), "job_scope": job_scope}

    def policy(self) -> dict[str, Any]:
        """Approval policy without a task (G23), so the start form can preview what each mode auto-runs."""
        with self._lock:
            return {"approval_policy": self._approval_policy(), "modes": list(_MODES),
                    "risk_order": list(_STEPS.keys())}

    def decisions(self, task_id: str) -> dict[str, Any]:
        """Recorded decisions for this task, newest-recorded last (frontend Q9): after a lost reply the
        client looks up an intent_id here to see what was recorded and by whom — decide is idempotent-safe
        (a decided id is refused, 409), so this is how the client reconciles without re-deciding."""
        with self._lock:
            store = self._store
            self._task_or_404(store, task_id)
            rows = store.approvals(task_id)
            items = [{"intent_id": r["intent_id"], "decision": r["decision"],
                      "decided_by": r["decided_by"], "decided_at": r["decided_at"],
                      "note": self._redactor.text(r["note"] or "") or None,
                      "type": r["type"], "risk": r["risk"],
                      "target": self._redactor.text(r["target"] or "")} for r in rows]
            return {"decisions": items}

    def stop(self, task_id: str, reason: str, actor: str) -> dict[str, Any]:
        with self._lock:
            store = self._store
            task = self._task_or_404(store, task_id)
            if task.status in TERMINAL_TASK_STATES:
                raise LiveConflict(f"task {task_id} is already {task.status}")
            reason = reason or f"stop requested via dashboard by {actor}"
            store.request_stop(task_id, reason)
            # A running task observes the flag in its loop and winds down (cooperative stop). A task
            # parked at waiting_approval (or never started) has NO live loop to observe the flag, so
            # finalise it here: cancel the open/waiting intents and mark it stopped. Only finalise when
            # this server is not the one running it and the status shows it is genuinely parked — a
            # 'running' status may belong to a loop in another process, which must wind itself down.
            parked = task.status in (CREATED, WAITING_APPROVAL) and not self._runs.is_running(task_id)
            if parked:
                store.cancel_open(task_id)
                store.update_task(task_id, status=STOPPED, ended_at=iso())
                return {"task_id": task_id, "stop_requested": True, "reason": reason, "status": STOPPED}
            return {"task_id": task_id, "stop_requested": True, "reason": reason, "status": "stopping"}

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
                # The same guarantee /approvals makes when it forms a group: one type, one risk AND one
                # true payload. Re-checked here (the enforcement boundary) so a client cannot bundle
                # differing actions under a single confirmation — grouping is on the real values, never
                # the redacted display text.
                payloads = {json.dumps(i.payload, sort_keys=True, default=str) for i in intents}
                if len(types) != 1 or len(risks) != 1 or len(payloads) != 1:
                    raise LiveConflict("a group must share one type, one risk level and one payload")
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
