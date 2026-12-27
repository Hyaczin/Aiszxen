"""Goal-driven offensive runner: plan -> validate -> approve -> execute -> record.

The runner turns an :class:`~aiszx.offensive.models.Task` into a sequence of bounded, validated
intents. Safety is layered: the planner only proposes actions whose preconditions exist in the
exploration graph; the validator re-checks every candidate against the engagement scope and the
configured risk/approval policy; the store leases work so two runners cannot execute the same
intent; and the tool adapters build commands through the existing ``ScopeGuard``/``ToolRunner``
boundary (no shell strings cross it).

Intents are executed sequentially: the adapters write the database (attempts, preconditions),
and SQLite has a single writer, so the loop keeps every write on the caller's thread.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from aiszx.core.errors import AiszxError, NotFoundError, ScopeError
from aiszx.core.fsutil import atomic_write_text
from aiszx.core.timeutil import iso, parse_iso, utcnow
from aiszx.offensive.msfrpc import MsfRpcError, MsfRpcServer
from aiszx.offensive.models import (
    APPROVED,
    AssetCandidate,
    BUDGET_EXHAUSTED,
    COMPLETED,
    EXECUTABLE_PHASES,
    INTENT_COMPLETED,
    INTENT_FAILED,
    PENDING_APPROVAL,
    PROPOSED,
    RUNNING,
    STOPPED,
    TERMINAL_TASK_STATES,
    WAITING_APPROVAL,
    Intent,
    IntentCandidate,
    Task,
    TaskPlan,
)
from aiszx.offensive.catalog import subgoal_done
from aiszx.offensive.planner import Planner
from aiszx.offensive.store import OffensiveStore
from aiszx.offensive.tools.adapters import execute
from aiszx.offensive.tools.base import ToolContext
from aiszx.offensive.validator import IntentRejected, IntentValidator
from aiszx.orchestrator.procutil import Owner
from aiszx.targets import resolver
from aiszx.targets.engagements import ACTIVE, Engagement
from aiszx.targets.identity import normalise_target

_MSF_SESSION_INTENTS = {"reverse_shell", "post_session", "local_exploit"}


class OffensiveRunner:
    """Drive one goal-driven offensive task against a registered, in-scope target."""

    def __init__(self, app, *, approve: Callable[[Intent], bool] | None = None,
                 progress: Callable[[str], None] | None = None,
                 cancel: threading.Event | None = None) -> None:
        self.app = app
        self.db = app.db
        self.config = app.config.offensive
        self.store = OffensiveStore(app.db, app.config.data_dir)
        self.planner = Planner(self.config)
        self.approve_cb = approve
        self.progress = progress or (lambda line: None)
        self.cancel = cancel or threading.Event()
        self.owner = Owner.current()
        self.max_workers = max(1, self.config.budget.max_concurrent_workers)
        self._msf: MsfRpcServer | None = None

    # -- task creation -------------------------------------------------------
    def create_task(self, engagement_slug: str, target_raw: str, *, goal: str,
                    objective: str = "web", mode: str = "assisted", phase: str = "recon",
                    budget: dict[str, Any] | None = None) -> Task:
        eng = self.app.engagements().get(engagement_slug)
        mgr = self.app.targets()
        target = mgr.get(eng, target_raw)
        validity = eng.validity()
        if validity != ACTIVE:
            raise ScopeError(f"engagement '{eng.slug}' is {validity}; testing is only allowed inside "
                             "its validity window (see `engagement update`)")
        if self.config.require_authorisation_ref and not eng.authorisation_ref:
            raise AiszxError(f"engagement '{eng.slug}' has no authorisation reference; add one with "
                             "`engagement update` before running an offensive task")
        decision = mgr.decide(target)
        if not decision.in_scope:
            raise ScopeError(f"{target.canonical} is not in scope ({'; '.join(decision.reasons)})")
        pinned = self._pinned_address(target)
        if self.config.auto_accept_vhosts:
            self._auto_accept_hints(eng, target)
        vhosts = [name for name in mgr.vhost_names(target) if mgr.vhost_decision(target, name).in_scope]
        run = self.app.layout.create_target_run(eng.slug, target.slug)
        self._write_scope_record(run.path, eng, target, pinned, decision)
        run_dir = run.path.relative_to(self.app.config.data_dir).as_posix()
        return self.store.create_task(
            engagement_id=eng.id, target_id=target.id, target_name=target.canonical, goal=goal,
            objective=objective, mode=mode, phase=phase, run_id=run.run_id, run_dir=run_dir,
            pinned_address=pinned, budget=budget or {}, owner_pid=None, owner_host=None, vhosts=vhosts,
            plan=TaskPlan.initial(objective).to_dict(),
        )

    def _auto_accept_hints(self, eng: Engagement, target) -> None:
        """Auto-accept in-scope hostname hints as vhosts (scope-checked), when enabled."""
        from aiszx.assessment.hints import collect
        from aiszx.assessment.knowledge import gather

        try:
            knowledge = gather(self.app.db, self.app.config.data_dir, target.id, target.canonical)
            hints = collect(knowledge, exclude=[target.canonical])
        except Exception:
            return
        mgr = self.app.targets()
        names: dict[str, str] = {}
        for hint in hints:
            try:
                if mgr.vhost_decision(target, hint.name).in_scope:
                    names[hint.name] = "auto"
            except Exception:
                continue
        if names:
            mgr.accept_vhosts(target, names)

    def propose_intent(self, task_ref: str, candidate: IntentCandidate) -> Intent:
        """Validate and add a single manually-proposed intent (e.g. a ``custom_command``).

        Unlike the deterministic planner, this lets an operator inject a specific action — such as a
        sandboxed ``custom_command``/``custom_poc`` — without an LLM. The candidate still passes the
        same scope/validator gate, and intrusive intents are parked at ``pending_approval`` for an
        explicit decision.
        """
        task = self.store.find_task(task_ref)
        if task is None:
            raise NotFoundError(f"no offensive task {task_ref!r}; see `offensive list`")
        if task.status in TERMINAL_TASK_STATES:
            raise AiszxError(f"task {task.id} is {task.status}; cannot add intents")
        eng = self._engagement(task)
        validator = IntentValidator(self.config, is_in_scope=self._scope_fn(eng),
                                    exists_asset=self._asset_exists(task.id))
        validated = validator.validate(candidate, mode=task.mode)
        for warning in validated.warnings:
            self.progress(f"warning: {warning}")
        state = PENDING_APPROVAL if validated.approval_required else APPROVED
        intent, created = self.store.add_intent(task.id, candidate, state=state)
        if not created:
            self.progress(f"intent already present: {intent.id}")
        return intent

    # -- execution -----------------------------------------------------------
    def run(self, task_ref: str) -> Task:
        task = self.store.find_task(task_ref)
        if task is None:
            raise NotFoundError(f"no offensive task {task_ref!r}; create one with `offensive run`")
        if task.status in TERMINAL_TASK_STATES:
            self.progress(f"task {task.id} is already {task.status}")
            return task
        self.store.recover_stale(task, max_attempts=self.config.budget.max_attempts)
        # Reset the wall-clock budget for this run session. ``max_duration_seconds`` bounds one
        # continuous execution, not the task's whole lifetime, so ``continue``/``resume`` start a
        # fresh clock instead of inheriting whatever was left over from the previous session.
        self.store.update_task(task.id, status=RUNNING, owner_pid=self.owner.pid, owner_host=self.owner.host,
                               started_at=iso(), ended_at=None, stop_requested=False, stop_reason=None, error=None)
        try:
            self._loop(task.id)
        finally:
            try:
                self._promote_findings(task)
            except Exception as exc:  # promotion must never hide the task result
                self.progress(f"[findings] promotion failed: {exc}")
            self.store.refresh_stats(task.id)
            if self._msf is not None:
                self._msf.stop()
        final = self.store.get_task(task.id)
        if final.status == RUNNING:  # cancelled or stopped before reaching a terminal state
            self.store.cancel_open(task.id)
            self.store.update_task(task.id, status=STOPPED, ended_at=iso())
        return self.store.get_task(task.id)

    # -- loop ------------------------------------------------------------------
    def _loop(self, task_id: str) -> None:
        while True:
            task = self.store.get_task(task_id)
            if self.cancel.is_set():
                self.store.request_stop(task_id, "cancelled by operator")
                break
            if self.store.stop_requested(task_id):
                break
            task = self._refresh_plan(task)
            if self._budget_exhausted(task):
                self.store.cancel_open(task_id)
                self.store.update_task(task_id, status=BUDGET_EXHAUSTED, ended_at=iso())
                break
            if task.phase == "reporting":
                self.store.cancel_open(task_id)
                self.store.update_task(task_id, status=COMPLETED, ended_at=iso())
                break
            added = self._plan(task)
            executed = self._drain(task)
            reflected = self._reflect(task)
            self._refresh_sessions(task)
            if self.store.pending_approvals(task_id):
                self.store.update_task(task_id, status=WAITING_APPROVAL)
                break
            if added == 0 and executed == 0 and reflected == 0:
                explored = self._explore(task)
                if explored == 0 and not self._advance(task):
                    break

    def _plan(self, task: Task) -> int:
        plan = self.planner.plan(task, self.store)
        for note in plan.notes:
            self.progress(f"note: {note}")
        return self._add_candidates(task, plan.candidates)

    def _reflect(self, task: Task) -> int:
        """Self-correction: requeue bounded failed intents, then let the LLM propose alternatives."""
        requeued = self.store.requeue_failed(task.id, max_attempts=self.config.budget.max_attempts)
        if requeued:
            self.progress(f"[reflect] requeued {requeued} failed intent(s) for retry")
        plan = self.planner.reflect(task, self.store)
        for note in plan.notes:
            self.progress(f"note: {note}")
        return self._add_candidates(task, plan.candidates)

    def _explore(self, task: Task) -> int:
        """Novel exploration: a last-chance LLM pass before advancing the phase."""
        plan = self.planner.explore(task, self.store)
        for note in plan.notes:
            self.progress(f"note: {note}")
        return self._add_candidates(task, plan.candidates)

    def _add_candidates(self, task: Task, candidates: list[IntentCandidate]) -> int:
        eng = self._engagement(task)
        validator = IntentValidator(self.config, is_in_scope=self._scope_fn(eng),
                                    exists_asset=self._asset_exists(task.id))
        added = 0
        for candidate in candidates:
            try:
                validated = validator.validate(candidate, mode=task.mode)
            except IntentRejected as exc:
                self.progress(f"[reject] {candidate.type} {candidate.target}: {exc}")
                continue
            for warning in validated.warnings:
                self.progress(f"       warning: {warning}")
            if validated.approval_required and self.approve_cb is None:
                _, created = self.store.add_intent(task.id, candidate, state=PENDING_APPROVAL)
                if created:
                    self.progress(f"[approval needed] {candidate.type} {candidate.target}")
                continue
            if validated.approval_required:
                intent, created = self.store.add_intent(task.id, candidate, state=PROPOSED)
                if not created:
                    continue
                decision = "approved" if self.approve_cb(intent) else "denied"
                self.store.decide(task.id, intent.id, decision, self.app.actor)
                self.progress(f"[{'approved' if decision == 'approved' else 'denied'}] {intent.type} {intent.target}")
                if decision != "approved":
                    continue
            else:
                _, created = self.store.add_intent(task.id, candidate, state=APPROVED)
                if not created:
                    continue
            added += 1
        return added

    def _drain(self, task: Task) -> int:
        executed = 0
        while not self.cancel.is_set() and not self.store.stop_requested(task.id):
            if self._budget_exhausted(self.store.get_task(task.id)):
                break
            claimed = self.store.claim_ready(task.id, self._owner(), self.max_workers)
            if not claimed:
                break
            self._execute_batch(task, claimed)
            executed += len(claimed)
        return executed

    def _refresh_plan(self, task: Task) -> Task:
        """Advance the active subgoal when its success condition is met by the current graph."""
        plan = task.plan
        if not plan or not plan.current:
            return task
        assets = self.store.assets(task.id)
        by_kind: dict[str, list] = {}
        for a in assets:
            by_kind.setdefault(a.kind, []).append(a)
        current = next((s for s in plan.subgoals if s.id == plan.current), None)
        if current and current.status == "active" and subgoal_done(current.id, by_kind):
            self.store.update_plan(task.id, plan.advance())
            return self.store.get_task(task.id)
        return task

    def _execute_batch(self, task: Task, intents: list[Intent]) -> None:
        eng = self._engagement(task)
        policy = self.app.scope().policy(eng)
        msfrpc = self._msfrpc() if any(i.type in _MSF_SESSION_INTENTS for i in intents) else None
        sessions: dict[str, str] = {}
        for s in self.store.assets(task.id, kind="session"):
            cookie = s.value.get("cookie")
            host = s.value.get("host")
            if cookie and host:
                sessions[host] = cookie
        contexts: dict[str, ToolContext] = {}
        for intent in intents:
            ctx = ToolContext(self.app, task, eng, self.store, self.store.task_dir(task),
                              cancel_event=self.cancel, progress=self.progress, policy=policy, msfrpc=msfrpc,
                              session_cookies=sessions)
            contexts[intent.id] = ctx
            ctx.record_context(intent)  # main-thread write: preconditions before execution
        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(intents))) as pool:
            futures = {pool.submit(self._run_intent, contexts[i.id], i): i for i in intents}
            for fut in as_completed(futures):
                intent = futures[fut]
                try:
                    outcome = fut.result()
                except Exception as exc:
                    self._fail_intent(task, intent, exc)
                    continue
                self._persist(task, intent, contexts[intent.id], outcome)

    @staticmethod
    def _run_intent(ctx: ToolContext, intent: Intent):
        return execute(intent, ctx)

    def _fail_intent(self, task: Task, intent: Intent, exc: Exception) -> None:
        self.store.finish_intent(task.id, intent.id, state=INTENT_FAILED,
                                 result={"summary": f"adapter error: {exc}"},
                                 error_class=type(exc).__name__, error_message=str(exc))
        self.progress(f"[FAIL] {intent.type} {intent.target}: {exc}")

    def _persist(self, task: Task, intent: Intent, ctx: ToolContext, outcome) -> None:
        ctx.record(intent, outcome)
        for asset in outcome.assets:
            self.store.add_asset(task.id, asset, source_intent_id=intent.id)
        self.store.record_evidence_files(task, ctx.artifact_dir(intent), intent.id,
                                         sensitive=outcome.sensitive)
        state = INTENT_COMPLETED if outcome.status == "ok" else INTENT_FAILED
        result = {
            "status": outcome.status,
            "summary": outcome.summary,
            "facts": {f.key: f.value for f in outcome.facts},
            "artifacts": outcome.artifacts,
            "limitations": outcome.limitations,
        }
        self.store.finish_intent(task.id, intent.id, state=state, result=result,
                                 error_class=None if state == INTENT_COMPLETED else "intent_failed",
                                 error_message=None if state == INTENT_COMPLETED else (outcome.error or outcome.summary))
        self.progress(f"[{outcome.status}] {intent.type} {intent.target}: {outcome.summary}")
        for limitation in outcome.limitations:
            self.progress(f"       note: {limitation}")
        self._close_reverification(task, intent, outcome)

    def _close_reverification(self, task: Task, intent: Intent, outcome) -> None:
        """Close an open proof gap: a re-verification re-run that reproduced confirms; one that
        failed rules the finding out. ``intent.source_ref`` is ``reverify:<finding id>``."""
        from aiszx.offensive.models import parse_reverify_ref

        finding_id = parse_reverify_ref(intent.source_ref)
        if not finding_id:
            return
        re_confirmed = outcome.status == "ok"
        self.store.record_reverification(finding_id, re_confirmed=re_confirmed,
                                         note=f"re-verification: {outcome.status}")
        self.progress(f"[reverify] finding {finding_id} -> {'confirmed' if re_confirmed else 'ruled_out'}")

    # -- helpers -------------------------------------------------------------
    def _advance(self, task: Task) -> bool:
        if task.phase not in EXECUTABLE_PHASES or task.phase == EXECUTABLE_PHASES[-1]:
            self.store.update_task(task.id, phase="reporting", status=COMPLETED, ended_at=iso())
            return False
        next_phase = EXECUTABLE_PHASES[EXECUTABLE_PHASES.index(task.phase) + 1]
        self.store.update_task(task.id, phase=next_phase)
        self.progress(f"phase: {next_phase}")
        return True

    def _budget_exhausted(self, task: Task) -> bool:
        budget = self.config.budget
        if self.store.cost(task.id).get("intents", 0) >= budget.max_intents:
            return True
        if task.started_at:
            try:
                if (utcnow() - parse_iso(task.started_at)).total_seconds() >= budget.max_duration_seconds:
                    return True
            except (TypeError, ValueError):
                pass
        return False

    def _promote_findings(self, task: Task) -> int:
        from aiszx.offensive.findings import drafts_from_assets

        promoted = 0
        for draft, asset in drafts_from_assets(self.store.assets(task.id)):
            _, created = self.store.record_finding(task, draft, intent_id=asset.source_intent_id)
            if created:
                promoted += 1
        if promoted:
            self.progress(f"[findings] {promoted} new finding(s) promoted from confirmed assets")
        return promoted

    def _engagement(self, task: Task) -> Engagement:
        row = self.db.query_one("SELECT * FROM engagements WHERE id = ?", (task.engagement_id,))
        if row is None:
            raise AiszxError(f"engagement {task.engagement_id} for task {task.id} no longer exists")
        return Engagement.from_row(row)

    def _scope_fn(self, eng: Engagement) -> Callable[[str], bool]:
        policy = self.app.scope().policy(eng)

        def is_in_scope(value: str) -> bool:
            host = value
            if host.startswith("["):
                end = host.find("]")
                host = host[1:end] if end >= 0 else host
            elif host.count(":") == 1:
                maybe_host, port = host.rsplit(":", 1)
                if port.isdigit():
                    host = maybe_host
            identity = normalise_target(host)
            if identity.is_ip:
                return policy.address_allowed(identity.canonical)
            return policy.evaluate(identity, resolver.resolve_host(identity.canonical)).in_scope

        return is_in_scope

    def _asset_exists(self, task_id: str) -> Callable[[str], bool]:
        def exists(anchor: str) -> bool:
            row = self.db.query_one(
                "SELECT 1 FROM offensive_exploration_nodes WHERE task_id = ? AND id = ?", (task_id, anchor))
            return row is not None

        return exists

    def _owner(self) -> str:
        return f"{self.owner.pid}@{self.owner.host}"

    def _msfrpc(self):
        if self._msf is None:
            cfg = self.config.msfrpc
            server = MsfRpcServer(host=cfg.host, port=cfg.port, user=cfg.user, password=cfg.password)
            try:
                server.start()
            except MsfRpcError as exc:
                self.progress(f"[msfrpc] {exc}")
                server.stop()
                return None
            self._msf = server
        return self._msf.client

    def _refresh_sessions(self, task: Task) -> None:
        if self._msf is None:
            return
        try:
            sessions = self._msf.client.list_sessions()
        except MsfRpcError:
            return
        known = {s.msf_session_id for s in self.store.sessions(task.id)}
        for sid, info in sessions.items():
            sid = str(sid)
            if sid in known or not isinstance(info, dict):
                continue
            host = info.get("tunnel_peer") or info.get("target_host") or task.target_name
            kind = info.get("type") or "shell"
            self.store.add_session(task.id, sid, str(host), str(kind), via=None)
            self.store.add_asset(task.id, AssetCandidate(
                "session", f"session:{sid}",
                {"msf_session_id": sid, "host": str(host), "kind": str(kind)}))
            self.progress(f"[session] {sid} ({kind}) from {host}")

    @staticmethod
    def _pinned_address(target) -> str | None:
        if target.identity.is_ip:
            return target.canonical
        for addr in target.addresses:
            if addr.in_scope:
                return addr.address
        return None

    def _write_scope_record(self, run_dir, eng, target, pinned, decision) -> None:
        record = {
            "recorded_at": iso(), "engagement": eng.slug, "authorisation_ref": eng.authorisation_ref,
            "validity": eng.validity(), "valid_from": eng.valid_from, "valid_until": eng.valid_until,
            "target": target.canonical, "pinned_address": pinned, "decision": decision.to_dict(),
            "rules": [r.to_dict() for r in self.app.scope().rules(eng)],
            "rules_of_engagement": eng.roe,
        }
        atomic_write_text(run_dir / "scope" / "scope.json", json.dumps(record, indent=2, sort_keys=True))
