"""Persistence for offensive tasks, assets, intents, approvals, graph and evidence.

All transitions that matter for safety (claiming an intent, approving it, completing it) are short
SQLite transactions. A runner claims work before starting a subprocess, so two runners cannot execute
the same intent; leases are renewed by the runner's heartbeat.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from aiszx.assessment.model import FindingDraft, finding_id
from aiszx.core.fsutil import is_within
from aiszx.core.ids import new_id
from datetime import datetime, timedelta, timezone

from aiszx.core.timeutil import iso
from aiszx.db.connection import Database
from aiszx.offensive.models import (
    APPROVED,
    Asset,
    AssetCandidate,
    CANCELLED,
    INTENT_COMPLETED,
    INTENT_FAILED,
    INTENT_RUNNING,
    Intent,
    IntentCandidate,
    PENDING_APPROVAL,
    PROPOSED,
    SUPERSEDED,
    SessionRecord,
    Task,
    TaskPlan,
    new_approval_id,
    new_asset_id,
    new_evidence_id,
    new_intent_id,
    new_session_id,
    new_task_id,
)

LEASE_SECONDS = 300
EVIDENCE_KINDS = ("raw_stdout", "raw_stderr", "parsed", "log", "report", "screenshot")


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _task(row) -> Task:
    return Task(
        id=row["id"], engagement_id=row["engagement_id"], target_id=row["target_id"],
        target_name=row["target_name"], goal=row["goal"], objective=row["objective"], mode=row["mode"],
        phase=row["phase"], status=row["status"], created_at=row["created_at"], updated_at=row["updated_at"],
        started_at=row["started_at"], ended_at=row["ended_at"], run_id=row["run_id"], run_dir=row["run_dir"],
        owner_pid=row["owner_pid"], owner_host=row["owner_host"], pinned_address=row["pinned_address"],
        budget=_loads(row["budget_json"], {}), stats=_loads(row["stats_json"], {}),
        stop_requested=bool(row["stop_requested"]), stop_reason=row["stop_reason"], error=row["error"],
        vhosts=_loads(row["vhosts_json"], []),
        plan=TaskPlan.from_dict(_loads(row["plan_json"], {})),
    )


def _asset(row) -> Asset:
    return Asset(
        id=row["id"], task_id=row["task_id"], kind=row["kind"], key=row["key"],
        value=_loads(row["value_json"], {}), source_intent_id=row["source_intent_id"],
        confidence=row["confidence"], sensitive=bool(row["sensitive"]),
        first_seen_at=row["first_seen_at"], last_seen_at=row["last_seen_at"],
    )


def _intent(row) -> Intent:
    return Intent(
        id=row["id"], task_id=row["task_id"], type=row["type"], target=row["target"], risk=row["risk"],
        phase=row["phase"], state=row["state"], payload=_loads(row["payload_json"], {}),
        rationale=row["rationale"], confidence=row["confidence"], source=row["source"],
        source_ref=row["source_ref"], requires=_loads(row["requires_json"], []),
        anchors=_loads(row["anchors_json"], []), fingerprint=row["fingerprint"], approval_id=row["approval_id"],
        attempts=row["attempts"], lease_owner=row["lease_owner"], lease_expires_at=row["lease_expires_at"],
        result=_loads(row["result_json"], {}), error_class=row["error_class"], error_message=row["error_message"],
        created_at=row["created_at"], updated_at=row["updated_at"], started_at=row["started_at"],
        ended_at=row["ended_at"],
    )


def _session(row) -> SessionRecord:
    return SessionRecord(
        id=row["id"], task_id=row["task_id"], msf_session_id=row["msf_session_id"],
        host=row["host"], kind=row["kind"], via=row["via"],
        opened_at=row["opened_at"], closed_at=row["closed_at"],
    )


class OffensiveStore:
    def __init__(self, db: Database, data_dir: Path) -> None:
        self.db = db
        self.data_dir = data_dir

    # -- tasks ---------------------------------------------------------------
    def create_task(self, *, engagement_id: str, target_id: str, target_name: str, goal: str,
                    objective: str, mode: str, phase: str, run_id: str, run_dir: str,
                    pinned_address: str | None, budget: dict[str, Any], owner_pid: int | None,
                    owner_host: str | None, vhosts: list[str] | None = None,
                    plan: dict[str, Any] | None = None) -> Task:
        now = iso()
        task_id = new_task_id()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO offensive_tasks (id, engagement_id, target_id, target_name, goal, objective, mode,"
                " phase, status, created_at, updated_at, started_at, run_id, run_dir, pinned_address, budget_json,"
                " stats_json, owner_pid, owner_host, vhosts_json, plan_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'created', ?, ?,"
                " ?, ?, ?, ?, ?, '{}', ?, ?, ?, ?)",
                (task_id, engagement_id, target_id, target_name, goal, objective, mode, phase, now, now, now,
                 run_id, run_dir, pinned_address, _json(budget), owner_pid, owner_host, _json(vhosts or []),
                 _json(plan or {})),
            )
            self.event(task_id, "task.created", f"task created in {mode} mode", context={
                "goal": goal, "objective": objective, "phase": phase, "budget": budget,
            })
            self.add_node(task_id, f"goal:{task_id}", "goal", task_id, goal, payload={
                "objective": objective, "mode": mode, "phase": phase,
            })
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> Task | None:
        row = self.db.query_one("SELECT * FROM offensive_tasks WHERE id = ?", (task_id.strip(),))
        return _task(row) if row else None

    def find_task(self, task_ref: str) -> Task | None:
        ref = task_ref.strip()
        row = self.db.query_one("SELECT * FROM offensive_tasks WHERE id = ? OR run_id = ? ORDER BY created_at DESC",
                                (ref, ref))
        return _task(row) if row else None

    def list_tasks(self, *, target_id: str | None = None, status: str | None = None) -> list[Task]:
        sql, args = "SELECT * FROM offensive_tasks", []
        where = []
        if target_id:
            where.append("target_id = ?")
            args.append(target_id)
        if status:
            where.append("status = ?")
            args.append(status)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC"
        return [_task(r) for r in self.db.query(sql, args)]

    def update_task(self, task_id: str, **fields: Any) -> None:
        allowed = {"status", "phase", "started_at", "ended_at", "owner_pid", "owner_host", "pinned_address",
                   "budget_json", "stats_json", "stop_requested", "stop_reason", "error", "objective", "mode",
                   "plan_json"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"cannot update offensive task field(s): {', '.join(sorted(unknown))}")
        fields["updated_at"] = iso()
        assignments = ", ".join(f"{name} = ?" for name in fields)
        with self.db.transaction():
            self.db.execute(f"UPDATE offensive_tasks SET {assignments} WHERE id = ?", (*fields.values(), task_id))

    def request_stop(self, task_id: str, reason: str) -> None:
        with self.db.transaction():
            self.db.execute(
                "UPDATE offensive_tasks SET stop_requested = 1, stop_reason = ?, updated_at = ? WHERE id = ?",
                (reason, iso(), task_id),
            )
            self.event(task_id, "task.stop_requested", reason, level="warning")

    def stop_requested(self, task_id: str) -> bool:
        row = self.db.query_one("SELECT stop_requested FROM offensive_tasks WHERE id = ?", (task_id,))
        return bool(row and row["stop_requested"])

    def update_plan(self, task_id: str, plan: TaskPlan) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE offensive_tasks SET plan_json = ?, updated_at = ? WHERE id = ?",
                            (_json(plan.to_dict()), iso(), task_id))

    def refresh_stats(self, task_id: str) -> dict[str, Any]:
        intents = {r["state"]: r["n"] for r in self.db.query(
            "SELECT state, COUNT(*) AS n FROM offensive_intents WHERE task_id = ? GROUP BY state", (task_id,))}
        severities = {r["severity"]: r["n"] for r in self.db.query(
            "SELECT severity, COUNT(*) AS n FROM findings WHERE origin = 'offensive' AND origin_ref = ?"
            " AND status = 'open' GROUP BY severity", (task_id,))}
        classifications = {r["classification"]: r["n"] for r in self.db.query(
            "SELECT COALESCE(analyst_classification, classification) AS classification, COUNT(*) AS n"
            " FROM findings WHERE origin = 'offensive' AND origin_ref = ? AND status = 'open'"
            " GROUP BY classification", (task_id,))}
        assets = self.db.query_one("SELECT COUNT(*) AS n FROM offensive_assets WHERE task_id = ?", (task_id,))["n"]
        pending = self.db.query_one("SELECT COUNT(*) AS n FROM offensive_intents WHERE task_id = ? AND state = ?",
                                    (task_id, PENDING_APPROVAL))["n"]
        stats = {
            "intents": intents, "assets": assets, "pending_approvals": pending,
            "findings": sum(severities.values()), "severities": severities, "classifications": classifications,
            "updated_at": iso(),
        }
        with self.db.transaction():
            self.db.execute("UPDATE offensive_tasks SET stats_json = ?, updated_at = ? WHERE id = ?",
                            (_json(stats), iso(), task_id))
        return stats

    # -- events --------------------------------------------------------------
    def event(self, task_id: str, event: str, message: str | None = None, *, level: str = "info",
              intent_id: str | None = None, context: dict[str, Any] | None = None) -> None:
        self.db.execute(
            "INSERT INTO offensive_events (task_id, intent_id, ts, level, event, message, context_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task_id, intent_id, iso(), level, event, message, _json(context or {})),
        )

    def events(self, task_id: str, limit: int = 500) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT * FROM offensive_events WHERE task_id = ? ORDER BY id DESC LIMIT ?",
                             (task_id, limit))
        return [dict(r) | {"context": _loads(r["context_json"], {})} for r in reversed(rows)]

    def record_attempt(self, intent_id: str, *, status: str, summary: str, exit_code: int | None,
                       duration_s: float, command: list[str], stdout_path: str | None,
                       stderr_path: str | None, error: str | None) -> None:
        """Persist one execution attempt of an intent as an auditable event."""
        row = self.db.query_one("SELECT task_id FROM offensive_intents WHERE id = ?", (intent_id,))
        if row is None:
            return
        self.event(row["task_id"], "intent.attempt", summary or status,
                   level="warning" if status != "ok" else "info", intent_id=intent_id,
                   context={"status": status, "exit_code": exit_code, "duration_s": duration_s,
                            "command": command, "stdout": stdout_path, "stderr": stderr_path,
                            "error": error})

    def record_preconditions(self, intent_id: str, preconditions: dict[str, Any]) -> None:
        """Persist the exact preconditions under which an intent ran, for later explanation."""
        row = self.db.query_one("SELECT task_id FROM offensive_intents WHERE id = ?", (intent_id,))
        if row is None:
            return
        self.event(row["task_id"], "intent.preconditions", None, intent_id=intent_id,
                   context=preconditions)

    # -- assets --------------------------------------------------------------
    def add_asset(self, task_id: str, candidate: AssetCandidate, *, source_intent_id: str | None = None) -> Asset:
        now = iso()
        with self.db.transaction():
            row = self.db.query_one(
                "SELECT * FROM offensive_assets WHERE task_id = ? AND kind = ? AND key = ?",
                (task_id, candidate.kind, candidate.key))
            if row is None:
                self.db.execute(
                    "INSERT INTO offensive_assets (id, task_id, kind, key, value_json, source_intent_id, confidence,"
                    " sensitive, first_seen_at, last_seen_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (new_asset_id(), task_id, candidate.kind, candidate.key, _json(candidate.value),
                     source_intent_id, candidate.confidence, int(candidate.sensitive), now, now),
                )
            else:
                merged = dict(_loads(row["value_json"], {}))
                merged.update(candidate.value)
                self.db.execute(
                    "UPDATE offensive_assets SET value_json = ?, last_seen_at = ?, confidence = ?, sensitive = ?,"
                    " source_intent_id = COALESCE(?, source_intent_id) WHERE id = ?",
                    (_json(merged), now, candidate.confidence, int(candidate.sensitive or bool(row["sensitive"])),
                     source_intent_id, row["id"]),
                )
        asset = self.asset(task_id, candidate.kind, candidate.key)
        assert asset is not None
        self.add_node(task_id, f"asset:{candidate.kind}:{candidate.key}", "asset", asset.id, candidate.key,
                      state=candidate.confidence, payload={"kind": candidate.kind, **candidate.value})
        if source_intent_id:
            self.add_edge(task_id, f"intent:{source_intent_id}", f"asset:{candidate.kind}:{candidate.key}", "produces")
        return asset

    def asset(self, task_id: str, kind: str, key: str) -> Asset | None:
        row = self.db.query_one(
            "SELECT * FROM offensive_assets WHERE task_id = ? AND kind = ? AND key = ?", (task_id, kind, key))
        return _asset(row) if row else None

    def assets(self, task_id: str, *, kind: str | None = None) -> list[Asset]:
        sql, args = "SELECT * FROM offensive_assets WHERE task_id = ?", [task_id]
        if kind:
            sql += " AND kind = ?"
            args.append(kind)
        sql += " ORDER BY kind, key"
        return [_asset(r) for r in self.db.query(sql, args)]

    # -- intents -------------------------------------------------------------
    def add_intent(self, task_id: str, candidate: IntentCandidate, *, state: str) -> tuple[Intent, bool]:
        now = iso()
        fingerprint = candidate.fingerprint()
        with self.db.transaction():
            row = self.db.query_one(
                "SELECT * FROM offensive_intents WHERE task_id = ? AND fingerprint = ?", (task_id, fingerprint))
            if row is not None:
                if row["state"] in (CANCELLED, SUPERSEDED):
                    # A system-cancelled/superseded intent must not permanently block re-proposal:
                    # after a budget stop the planner re-proposes the same action (e.g. an approved
                    # ``rce_command`` that never ran). Reactivate the existing row in place — the
                    # (task_id, fingerprint) UNIQUE constraint forbids a second row — and clear its
                    # prior conclusion so it retries as if freshly proposed.
                    self.db.execute(
                        "UPDATE offensive_intents SET state = ?, result_json = '{}', error_class = NULL,"
                        " error_message = NULL, attempts = 0, started_at = NULL, ended_at = NULL, updated_at = ?"
                        " WHERE id = ? AND task_id = ?",
                        (state, now, row["id"], task_id))
                    self.add_node(task_id, f"intent:{row['id']}", "intent", row["id"],
                                  f"{candidate.type} {candidate.target}", state=state,
                                  payload={"type": candidate.type, "risk": self._risk(candidate.type),
                                           "phase": self._phase(candidate), "source": candidate.source})
                    return self.get_intent(row["id"]), True
                # Denied/completed/failed/active intents still deduplicate as before.
                return _intent(row), False
            intent_id = new_intent_id()
            self.db.execute(
                "INSERT INTO offensive_intents (id, task_id, type, target, risk, phase, state, payload_json,"
                " rationale, confidence, source, source_ref, requires_json, anchors_json, fingerprint, created_at,"
                " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (intent_id, task_id, candidate.type, candidate.target, self._risk(candidate.type), self._phase(candidate),
                 state, _json(candidate.payload), candidate.rationale, candidate.confidence, candidate.source,
                 candidate.source_ref, _json(candidate.requires), _json(candidate.anchors), fingerprint, now, now),
            )
            self.add_node(task_id, f"intent:{intent_id}", "intent", intent_id,
                          f"{candidate.type} {candidate.target}", state=state,
                          payload={"type": candidate.type, "risk": self._risk(candidate.type),
                                   "phase": self._phase(candidate), "source": candidate.source})
            self.add_edge(task_id, f"goal:{task_id}", f"intent:{intent_id}", "plans")
            for anchor in candidate.anchors:
                self.add_edge(task_id, anchor if ":" in anchor else f"asset:{anchor}",
                              f"intent:{intent_id}", "anchors")
            for req in candidate.requires:
                self.add_edge(task_id, f"intent:{req}", f"intent:{intent_id}", "requires")
        intent = self.get_intent(intent_id)
        assert intent is not None
        return intent, True

    @staticmethod
    def _risk(intent_type: str) -> str:
        from aiszx.offensive.models import INTENT_TYPES

        return INTENT_TYPES[intent_type].risk

    @staticmethod
    def _phase(candidate: IntentCandidate) -> str:
        from aiszx.offensive.models import INTENT_TYPES

        return candidate.phase or INTENT_TYPES[candidate.type].phase

    def get_intent(self, intent_id: str) -> Intent | None:
        row = self.db.query_one("SELECT * FROM offensive_intents WHERE id = ?", (intent_id,))
        return _intent(row) if row else None

    def intents(self, task_id: str, *, state: str | None = None, phase: str | None = None,
                limit: int | None = None) -> list[Intent]:
        sql, args = "SELECT * FROM offensive_intents WHERE task_id = ?", [task_id]
        if state:
            sql += " AND state = ?"
            args.append(state)
        if phase:
            sql += " AND phase = ?"
            args.append(phase)
        sql += " ORDER BY created_at, id"
        if limit:
            sql += " LIMIT ?"
            args.append(limit)
        return [_intent(r) for r in self.db.query(sql, args)]

    def count_intents(self, task_id: str) -> int:
        return int(self.db.query_one("SELECT COUNT(*) AS n FROM offensive_intents WHERE task_id = ?",
                                     (task_id,))["n"])

    def count_by_type(self, task_id: str, intent_type: str) -> int:
        return int(self.db.query_one(
            "SELECT COUNT(*) AS n FROM offensive_intents WHERE task_id = ? AND type = ?",
            (task_id, intent_type))["n"])

    def cost(self, task_id: str) -> dict[str, int]:
        """Return the task's action-budget usage: total intents plus a per-type breakdown."""
        by_type = {r["type"]: r["n"] for r in self.db.query(
            "SELECT type, COUNT(*) AS n FROM offensive_intents WHERE task_id = ? GROUP BY type", (task_id,))}
        return {"intents": sum(by_type.values()), **by_type}

    def claim(self, task_id: str, phase: str, owner: str, limit: int) -> list[Intent]:
        """Atomically move up to ``limit`` approved intents to running and lease them."""
        now = datetime.now(timezone.utc)
        expires = iso(now + timedelta(seconds=LEASE_SECONDS))
        stale = iso(now)
        claimed: list[Intent] = []
        with self.db.transaction():
            rows = self.db.query(
                "SELECT * FROM offensive_intents WHERE task_id = ? AND phase = ? AND state = ?"
                " AND (lease_expires_at IS NULL OR lease_expires_at < ?) ORDER BY created_at, id LIMIT ?",
                (task_id, phase, APPROVED, stale, limit),
            )
            for row in rows:
                cur = self.db.execute(
                    "UPDATE offensive_intents SET state = ?, lease_owner = ?, lease_expires_at = ?,"
                    " attempts = attempts + 1, started_at = COALESCE(started_at, ?), updated_at = ?"
                    " WHERE id = ? AND state = ?",
                    (INTENT_RUNNING, owner, expires, iso(), iso(), row["id"], APPROVED),
                )
                if cur.rowcount:
                    claimed.append(self.get_intent(row["id"]))  # type: ignore[arg-type]
        return claimed

    def claim_ready(self, task_id: str, owner: str, limit: int) -> list[Intent]:
        """Atomically claim approved intents whose ``requires`` are all satisfied (any phase)."""
        now = datetime.now(timezone.utc)
        expires = iso(now + timedelta(seconds=LEASE_SECONDS))
        stale = iso(now)
        claimed: list[Intent] = []
        with self.db.transaction():
            rows = self.db.query(
                "SELECT * FROM offensive_intents WHERE task_id = ? AND state = ?"
                " AND (lease_expires_at IS NULL OR lease_expires_at < ?) ORDER BY created_at, id",
                (task_id, APPROVED, stale),
            )
            for row in rows:
                if len(claimed) >= limit:
                    break
                requires = _loads(row["requires_json"], [])
                if requires and not self._requires_satisfied(task_id, requires):
                    continue
                cur = self.db.execute(
                    "UPDATE offensive_intents SET state = ?, lease_owner = ?, lease_expires_at = ?,"
                    " attempts = attempts + 1, started_at = COALESCE(started_at, ?), updated_at = ?"
                    " WHERE id = ? AND state = ?",
                    (INTENT_RUNNING, owner, expires, iso(), iso(), row["id"], APPROVED),
                )
                if cur.rowcount:
                    claimed.append(self.get_intent(row["id"]))  # type: ignore[arg-type]
        return claimed

    def _requires_satisfied(self, task_id: str, requires: list[str]) -> bool:
        for req in requires:
            row = self.db.query_one(
                "SELECT state FROM offensive_intents WHERE task_id = ? AND id = ?", (task_id, req))
            if row is None or row["state"] != INTENT_COMPLETED:
                return False
        return True

    def renew_lease(self, task_id: str, intent_ids: Iterable[str], owner: str) -> None:
        ids = list(intent_ids)
        if not ids:
            return
        expires = iso(datetime.now(timezone.utc) + timedelta(seconds=LEASE_SECONDS))
        marks = ",".join("?" * len(ids))
        with self.db.transaction():
            self.db.execute(
                f"UPDATE offensive_intents SET lease_expires_at = ? WHERE task_id = ? AND lease_owner = ?"
                f" AND state = ? AND id IN ({marks})",
                (expires, task_id, owner, INTENT_RUNNING, *ids),
            )

    def finish_intent(self, task_id: str, intent_id: str, *, state: str, result: dict[str, Any],
                      error_class: str | None = None, error_message: str | None = None) -> None:
        now = iso()
        with self.db.transaction():
            self.db.execute(
                "UPDATE offensive_intents SET state = ?, result_json = ?, error_class = ?, error_message = ?,"
                " lease_owner = NULL, lease_expires_at = NULL, ended_at = ?, updated_at = ? WHERE id = ? AND task_id = ?",
                (state, _json(result), error_class, error_message, now, now, intent_id, task_id),
            )
            row = self.db.query_one("SELECT type, target, state FROM offensive_intents WHERE id = ?", (intent_id,))
            if row:
                self.add_node(task_id, f"intent:{intent_id}", "intent", intent_id,
                              f"{row['type']} {row['target']}", state=row["state"],
                              payload={"type": row["type"], "target": row["target"]})
                self.event(task_id, f"intent.{state}", row["target"], level="info" if state == INTENT_COMPLETED else "warning",
                           intent_id=intent_id, context={"error": error_message})
            self._add_fact_nodes(task_id, intent_id, result)

    def _add_fact_nodes(self, task_id: str, intent_id: str, result: dict[str, Any]) -> None:
        facts = result.get("facts") or {}
        for i, (key, value) in enumerate(sorted(facts.items())):
            if isinstance(value, (dict, list)):
                value = _json(value)
            node = f"fact:{intent_id}:{i}"
            self.add_node(task_id, node, "fact", intent_id, f"{key} = {str(value)[:160]}",
                          payload={"key": key, "value": value})
            self.add_edge(task_id, f"intent:{intent_id}", node, "produces")

    def recover_stale(self, task: Task, *, max_attempts: int) -> int:
        """Return running intents with expired leases to the queue (or fail them)."""
        recovered = 0
        now = iso()
        with self.db.transaction():
            for row in self.db.query(
                "SELECT * FROM offensive_intents WHERE task_id = ? AND state = ?"
                " AND (lease_expires_at IS NULL OR lease_expires_at < ?)",
                (task.id, INTENT_RUNNING, now),
            ):
                if row["attempts"] >= max_attempts:
                    self.db.execute(
                        "UPDATE offensive_intents SET state = ?, error_class = 'stale_lease',"
                        " error_message = 'runner lease expired before completion', lease_owner = NULL,"
                        " lease_expires_at = NULL, ended_at = ?, updated_at = ? WHERE id = ?",
                        (INTENT_FAILED, now, now, row["id"]),
                    )
                else:
                    self.db.execute(
                        "UPDATE offensive_intents SET state = ?, lease_owner = NULL, lease_expires_at = NULL,"
                        " updated_at = ? WHERE id = ?", (APPROVED, now, row["id"]),
                    )
                recovered += 1
        return recovered

    def requeue_failed(self, task_id: str, *, max_attempts: int) -> int:
        with self.db.transaction():
            cur = self.db.execute(
                "UPDATE offensive_intents SET state = ?, error_class = NULL, error_message = NULL, ended_at = NULL,"
                " updated_at = ? WHERE task_id = ? AND state = ? AND attempts < ?",
                (APPROVED, iso(), task_id, INTENT_FAILED, max_attempts),
            )
            return int(cur.rowcount)

    def cancel_open(self, task_id: str, states: Iterable[str] = (PROPOSED, PENDING_APPROVAL, APPROVED)) -> int:
        with self.db.transaction():
            marks = ",".join("?" * len(tuple(states)))
            cur = self.db.execute(
                f"UPDATE offensive_intents SET state = ?, updated_at = ? WHERE task_id = ? AND state IN ({marks})",
                (CANCELLED, iso(), task_id, *tuple(states)),
            )
            return int(cur.rowcount)

    # -- approvals -----------------------------------------------------------
    def pending_approvals(self, task_id: str) -> list[Intent]:
        return self.intents(task_id, state=PENDING_APPROVAL)

    def decide(self, task_id: str, intent_id: str, decision: str, actor: str, note: str | None = None) -> Intent:
        if decision not in ("approved", "denied"):
            raise ValueError("decision must be 'approved' or 'denied'")
        now = iso()
        with self.db.transaction():
            row = self.db.query_one("SELECT * FROM offensive_intents WHERE id = ? AND task_id = ?",
                                    (intent_id, task_id))
            if row is None:
                raise KeyError(intent_id)
            if row["state"] not in (PENDING_APPROVAL, PROPOSED):
                raise ValueError(f"intent {intent_id} is {row['state']}, not awaiting a decision")
            approval_id = new_approval_id()
            self.db.execute(
                "INSERT INTO offensive_approvals (id, task_id, intent_id, decision, decided_by, decided_at, note)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)", (approval_id, task_id, intent_id, decision, actor, now, note),
            )
            self.db.execute(
                "UPDATE offensive_intents SET state = ?, approval_id = ?, updated_at = ? WHERE id = ?",
                (APPROVED if decision == "approved" else "denied", approval_id, now, intent_id),
            )
            self.add_node(task_id, f"intent:{intent_id}", "intent", intent_id,
                          f"{row['type']} {row['target']}", state=decision, payload={"approval": approval_id})
            self.event(task_id, f"approval.{decision}", row["target"], level="warning" if decision == "denied" else "info",
                       intent_id=intent_id, context={"actor": actor, "note": note})
        intent = self.get_intent(intent_id)
        assert intent is not None
        return intent

    def approvals(self, task_id: str) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT a.*, i.type, i.target, i.risk FROM offensive_approvals a"
            " JOIN offensive_intents i ON i.id = a.intent_id WHERE a.task_id = ? ORDER BY a.decided_at", (task_id,))
        return [dict(r) for r in rows]

    # -- findings ------------------------------------------------------------
    def record_finding(self, task: Task, draft: FindingDraft, *, intent_id: str | None,
                       facts: dict[str, Any] | None = None) -> tuple[str, bool]:
        fp = draft.fingerprint(task.target_name)
        fid = finding_id(fp)
        now = iso()
        details = dict(draft.details)
        details.setdefault("offensive", {
            "task": task.id, "intent": intent_id, "facts": facts or {},
        })
        evidence = draft.evidence_refs()
        with self.db.transaction():
            row = self.db.query_one("SELECT * FROM findings WHERE id = ?", (fid,))
            if row is None:
                self.db.execute(
                    "INSERT INTO findings (rule_id, title, service_key, location, description, impact, recommendation,"
                    " next_steps_json, severity, confidence, classification, evidence_json, details_json,"
                    " last_seen_at, id, target_id, fingerprint, first_seen_at, status, origin, origin_ref)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', 'offensive', ?)",
                    (draft.rule_id, draft.title, draft.service_key, draft.location, draft.description, draft.impact,
                     draft.recommendation, _json(draft.next_steps), draft.severity, draft.confidence,
                     draft.classification, _json(evidence), _json(details), now, fid, task.target_id, fp, now, task.id),
                )
                created = True
            else:
                if row["origin"] != "offensive":
                    raise ValueError(f"finding fingerprint collision with assessment finding {fid}")
                self.db.execute(
                    "UPDATE findings SET title = ?, service_key = ?, location = ?, description = ?, impact = ?,"
                    " recommendation = ?, next_steps_json = ?, severity = ?, confidence = ?, classification = ?,"
                    " evidence_json = ?, details_json = ?, last_seen_at = ?, status = 'open' WHERE id = ?",
                    (draft.title, draft.service_key, draft.location, draft.description, draft.impact,
                     draft.recommendation, _json(draft.next_steps), draft.severity, draft.confidence,
                     draft.classification, _json(evidence), _json(details), now, fid),
                )
                created = False
            self.add_node(task.id, f"finding:{fid}", "finding", fid, draft.title,
                          state=draft.classification, payload={
                              "severity": draft.severity, "confidence": draft.confidence, "rule": draft.rule_id,
                          })
            if intent_id:
                self.add_edge(task.id, f"intent:{intent_id}", f"finding:{fid}", "produces")
            for _ref in draft.evidence:
                self.add_edge(task.id, f"finding:{fid}", f"fact:{intent_id}:0", "supports")
            return fid, created

    def update_finding(self, finding_id_value: str, *, classification: str | None = None,
                       confidence: str | None = None, details_patch: dict[str, Any] | None = None,
                       analyst_note: str | None = None) -> None:
        row = self.db.query_one("SELECT * FROM findings WHERE id = ?", (finding_id_value,))
        if row is None:
            return
        fields: dict[str, Any] = {"last_seen_at": iso()}
        if classification and not row["analyst_classification"]:
            fields["classification"] = classification
        if confidence:
            fields["confidence"] = confidence
        if details_patch:
            details = _loads(row["details_json"], {})
            details.update(details_patch)
            fields["details_json"] = _json(details)
        if analyst_note:
            fields["analyst_notes"] = analyst_note
        assignments = ", ".join(f"{k} = ?" for k in fields)
        with self.db.transaction():
            self.db.execute(f"UPDATE findings SET {assignments} WHERE id = ?", (*fields.values(), finding_id_value))
            if classification:
                self.add_node_for_existing_finding(finding_id_value, classification)

    def record_reverification(self, finding_id_value: str, *, re_confirmed: bool | None,
                              note: str | None = None) -> bool:
        """Apply an independent re-verification ("prove it") verdict to a finding.

        ``re_confirmed=True`` closes the proof gap as a confirmed observation; ``False`` rules the
        finding out as a false positive; ``None`` records an inconclusive pass. The verdict is kept
        on the analyst channel so it survives re-assessment and reaches reports.
        """
        from aiszx.offensive.proof import reverify

        row = self.db.query_one("SELECT * FROM findings WHERE id = ?", (finding_id_value,))
        if row is None:
            return False
        verdict = reverify(row["classification"], re_confirmed=re_confirmed)
        now = iso()
        with self.db.transaction():
            self.db.execute(
                "UPDATE findings SET analyst_classification = ?, analyst_notes = COALESCE(?, analyst_notes),"
                " analyst_updated_at = ?, last_seen_at = ? WHERE id = ?",
                (verdict, note or f"re-verification: {verdict}", now, now, finding_id_value),
            )
            self.add_node_for_existing_finding(finding_id_value, verdict)
        return True

    def reverifiable_findings(self, task_id: str) -> list[dict[str, Any]]:
        """Open-proof-gap findings whose producing intent can be independently re-verified.

        Returns one dict per re-runnable finding: ``{finding_id, type, target, payload}`` — the
        exact inputs to re-run the producing intent for a clean "prove it" pass.
        """
        from aiszx.offensive.proof import PROOF_OPEN, is_reverifiable, proof_state

        out: list[dict[str, Any]] = []
        for row in self.db.query(
            "SELECT id, classification, details_json FROM findings WHERE origin = 'offensive'"
            " AND origin_ref = ? AND status = 'open'", (task_id,)):
            if proof_state(row["classification"]) != PROOF_OPEN:
                continue
            details = _loads(row["details_json"], {})
            intent_id = (details.get("offensive") or {}).get("intent")
            if not intent_id:
                continue
            irow = self.db.query_one(
                "SELECT type, target, payload_json FROM offensive_intents WHERE id = ?", (intent_id,))
            if irow is None or not is_reverifiable(irow["type"]):
                continue
            out.append({"finding_id": row["id"], "type": irow["type"], "target": irow["target"],
                        "payload": _loads(irow["payload_json"], {})})
        return out

    def record_traffic(self, task_id: str, *, intent_id: str | None, method: str, url: str,
                       host: str, req_hash: str, resp_hash: str) -> str:
        """Record one captured request/response pair from the recording proxy, bound to an intent."""
        now = iso()
        traffic_id = new_evidence_id()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO offensive_traffic (id, task_id, intent_id, method, url, host,"
                " req_hash, resp_hash, captured_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (traffic_id, task_id, intent_id, method, url, host, req_hash, resp_hash, now),
            )
        return traffic_id

    def add_node_for_existing_finding(self, finding_id_value: str, state: str) -> None:
        row = self.db.query_one("SELECT * FROM findings WHERE id = ?", (finding_id_value,))
        if row and row["origin_ref"]:
            self.add_node(row["origin_ref"], f"finding:{finding_id_value}", "finding", finding_id_value,
                          row["title"], state=state)

    def findings(self, task_id: str) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT rule_id, title, severity, confidence, classification, status FROM findings"
            " WHERE origin = 'offensive' AND origin_ref = ? ORDER BY severity, title", (task_id,))
        return [dict(r) for r in rows]

    # -- credentials (operator-supplied, for authenticated scanning) ---------
    def add_credential(self, target_id: str, protocol: str, username: str, password: str) -> bool:
        """Add or update an operator-supplied credential. Returns True if newly created."""
        now = iso()
        with self.db.transaction():
            row = self.db.query_one(
                "SELECT id FROM offensive_credentials WHERE target_id = ? AND protocol = ? AND username = ?",
                (target_id, protocol, username))
            if row is None:
                self.db.execute(
                    "INSERT INTO offensive_credentials (id, target_id, protocol, username, password, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (new_id(), target_id, protocol, username, password, now, now))
                return True
            self.db.execute(
                "UPDATE offensive_credentials SET password = ?, updated_at = ? WHERE id = ?",
                (password, now, row["id"]))
            return False

    def credentials_for(self, target_id: str) -> list[dict[str, str]]:
        rows = self.db.query(
            "SELECT protocol, username, password FROM offensive_credentials WHERE target_id = ?"
            " ORDER BY protocol, username", (target_id,))
        return [dict(r) for r in rows]

    def list_credentials(self, target_id: str) -> list[dict[str, str]]:
        rows = self.db.query(
            "SELECT protocol, username, created_at, updated_at FROM offensive_credentials WHERE target_id = ?"
            " ORDER BY protocol, username", (target_id,))
        return [dict(r) for r in rows]

    def remove_credential(self, target_id: str, protocol: str, username: str) -> bool:
        with self.db.transaction():
            cur = self.db.execute(
                "DELETE FROM offensive_credentials WHERE target_id = ? AND protocol = ? AND username = ?",
                (target_id, protocol, username))
            return cur.rowcount > 0

    # -- exploration graph ---------------------------------------------------
    def add_node(self, task_id: str, node_id: str, kind: str, ref_id: str | None, label: str, *,
                 state: str = "", payload: dict[str, Any] | None = None) -> None:
        now = iso()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO offensive_exploration_nodes (id, task_id, kind, ref_id, label, state, payload_json,"
                " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (task_id, id) DO UPDATE SET label = excluded.label, state = excluded.state,"
                " payload_json = excluded.payload_json, updated_at = excluded.updated_at",
                (node_id, task_id, kind, ref_id, label[:500], state, _json(payload or {}), now, now),
            )

    def add_edge(self, task_id: str, src: str, dst: str, relation: str,
                 meta: dict[str, Any] | None = None) -> None:
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO offensive_exploration_edges (task_id, src, dst, relation, meta_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (task_id, src, dst, relation) DO NOTHING",
                (task_id, src, dst, relation, _json(meta or {}), iso()),
            )

    def graph(self, task_id: str) -> dict[str, Any]:
        nodes = [dict(r) | {"payload": _loads(r["payload_json"], {})} for r in self.db.query(
            "SELECT * FROM offensive_exploration_nodes WHERE task_id = ? ORDER BY kind, id", (task_id,))]
        edges = [dict(r) | {"meta": _loads(r["meta_json"], {})} for r in self.db.query(
            "SELECT * FROM offensive_exploration_edges WHERE task_id = ? ORDER BY relation, src, dst", (task_id,))]
        return {"nodes": nodes, "edges": edges}

    # -- evidence ------------------------------------------------------------
    def add_evidence(self, task: Task, path: Path, *, kind: str, intent_id: str | None = None,
                     description: str | None = None, sensitive: bool = False) -> dict[str, Any] | None:
        if kind not in EVIDENCE_KINDS:
            raise ValueError(f"invalid evidence kind {kind!r}")
        path = path.resolve()
        run_dir = (self.data_dir / task.run_dir).resolve()
        if not is_within(path, run_dir) or not path.is_file():
            return None
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        rel = path.relative_to(self.data_dir.resolve()).as_posix()
        now = iso()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO offensive_evidence (id, task_id, intent_id, kind, rel_path, sha256, size_bytes,"
                " sensitive, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (task_id, rel_path) DO UPDATE SET sha256 = excluded.sha256,"
                " size_bytes = excluded.size_bytes, intent_id = COALESCE(excluded.intent_id, intent_id),"
                " description = COALESCE(excluded.description, description)",
                (new_evidence_id(), task.id, intent_id, kind, rel, digest.hexdigest(), size, int(sensitive),
                 description, now),
            )
        return {"path": rel, "sha256": digest.hexdigest(), "size": size, "kind": kind,
                "sensitive": sensitive, "description": description}

    def evidence(self, task_id: str, *, include_sensitive: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM offensive_evidence WHERE task_id = ?"
        if not include_sensitive:
            sql += " AND sensitive = 0"
        sql += " ORDER BY created_at, rel_path"
        return [dict(r) for r in self.db.query(sql, (task_id,))]

    def record_evidence_files(self, task: Task, attempt_dir: Path, intent_id: str, *,
                              sensitive: bool = False) -> list[dict[str, Any]]:
        registered = []
        for path in sorted(attempt_dir.rglob("*")):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            kind = "parsed" if suffix in (".json", ".jsonl", ".xml", ".csv") else "raw_stdout"
            if path.name.endswith(".stderr.txt") or path.name.endswith(".err"):
                kind = "raw_stderr"
            if suffix in (".png", ".jpg", ".jpeg"):
                kind = "screenshot"
            ev = self.add_evidence(task, path, kind=kind, intent_id=intent_id,
                                   description=path.name, sensitive=sensitive)
            if ev:
                registered.append(ev)
        return registered

    def task_dir(self, task: Task) -> Path:
        return self.data_dir / task.run_dir

    # -- sessions ------------------------------------------------------------
    def add_session(self, task_id: str, msf_session_id: str, host: str, kind: str,
                    via: str | None) -> SessionRecord:
        now = iso()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO offensive_sessions (id, task_id, msf_session_id, host, kind, via, opened_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (new_session_id(), task_id, str(msf_session_id), host, kind, via, now))
        record = self.get_session(task_id, msf_session_id)
        assert record is not None
        return record

    def get_session(self, task_id: str, msf_session_id: str) -> SessionRecord | None:
        row = self.db.query_one(
            "SELECT * FROM offensive_sessions WHERE task_id = ? AND msf_session_id = ? ORDER BY opened_at DESC",
            (task_id, str(msf_session_id)))
        return _session(row) if row else None

    def sessions(self, task_id: str) -> list[SessionRecord]:
        rows = self.db.query("SELECT * FROM offensive_sessions WHERE task_id = ? ORDER BY opened_at", (task_id,))
        return [_session(r) for r in rows]

    def active_sessions(self, task_id: str) -> list[SessionRecord]:
        rows = self.db.query(
            "SELECT * FROM offensive_sessions WHERE task_id = ? AND closed_at IS NULL ORDER BY opened_at", (task_id,))
        return [_session(r) for r in rows]

    def close_session(self, task_id: str, msf_session_id: str) -> None:
        with self.db.transaction():
            self.db.execute(
                "UPDATE offensive_sessions SET closed_at = ? WHERE task_id = ? AND msf_session_id = ? AND closed_at IS NULL",
                (iso(), task_id, str(msf_session_id)))
