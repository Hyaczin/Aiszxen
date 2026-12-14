"""Data-access layer for the dashboard API.

Every method returns plain JSON-serialisable dicts shaped exactly as ``API-CONTRACT.md`` specifies.
Redaction is inherited for free: the per-target report comes from ``ReportBuilder.build`` which runs
the whole model through the redactor. Overview/detail aggregates carry only counts, slugs and
timestamps — never tool output — so they are safe without a report build.
"""

from __future__ import annotations

import json
import os
import shlex
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aiszx.app import AppContext
from aiszx.assessment.coverage import duration_seconds
from aiszx.core.errors import AiszxError
from aiszx.core.paths import APP_NAME, xdg_data_home
from aiszx.core.timeutil import iso
from aiszx.orchestrator.state import ExecutionStore
from aiszx.reporting.builder import ReportBuilder
from aiszx.reporting.redact import Redactor
from aiszx.reporting.settings import load_report_settings

SEVERITIES = ("info", "low", "medium", "high", "critical")
_ZERO_SEV = {s: 0 for s in SEVERITIES}


class NotFound(AiszxError):
    """Requested engagement or target does not exist."""


class Conflict(AiszxError):
    """The request is understood but cannot be served as asked (maps to HTTP 409).

    Defined here, not imported from live.py, because live.py imports this module; reusing
    LiveConflict would be an import cycle. The server maps both to 409 identically."""


def _zero_sev() -> dict[str, int]:
    return dict(_ZERO_SEV)


def _rule_dict(r) -> dict[str, Any]:
    """One scope rule as the contract's { action, type, value, note }."""
    return {"action": r.action, "type": r.rule_type, "value": r.value, "note": r.note}


def _profile(value: str | None) -> str | None:
    """A run's profile, or null when it has none. The engine stores the literal sentinel ``"-"`` for
    commands with no scan profile (report, assess); the API reports that as ``null`` (G35), matching the
    'null when absent' convention so the frontend needs no special-case for the dash."""
    return value if value and value != "-" else None


def scope_state(tm, target) -> str:
    """Scope tri-state the contract requires: in_scope / out_of_scope / undecided.
    Shared by the read API and the live API so one definition serves both."""
    try:
        decision = tm.decide(target)
    except Exception:
        return "undecided"
    if decision is None:
        return "undecided"
    if not target.current_addresses and target.kind == "hostname":
        # an unresolved hostname has no address to decide on
        return "undecided"
    return "in_scope" if decision.in_scope else "out_of_scope"


class DashboardService:
    """Read-only views over the engine. One instance per server; DB access is serialised."""

    def __init__(self, app: AppContext, *, lock: "threading.Lock | None" = None) -> None:
        self.app = app
        # One SQLite connection is shared across the threaded server's handler threads; every access
        # is serialised through this lock. When the server runs both services over the same connection
        # it passes a single shared lock so a read and a live call can never touch it concurrently.
        self._lock = lock or threading.Lock()
        self._redactor = Redactor()  # for history/compare, which read raw store rows (not the report model)

    # -- helpers ------------------------------------------------------------
    def _engagement(self, slug: str):
        eng = self.app.engagements().find(slug)
        if eng is None:
            raise NotFound(f"engagement {slug!r} not found")
        return eng

    def _target(self, eng, raw: str):
        tm = self.app.targets()
        t = tm.find(eng, raw)
        if t is None:
            raise NotFound(f"target {raw!r} not found in engagement {eng.slug!r}")
        return t

    def _scope_state(self, tm, target) -> str:
        return scope_state(tm, target)

    def _open_severity_counts(self) -> dict[str, dict[str, int]]:
        """target_id -> {severity: count} for open, non-false-positive findings."""
        rows = self.app.db.query(
            "SELECT target_id, severity, COUNT(*) AS n FROM findings"
            " WHERE status = 'open'"
            "   AND COALESCE(NULLIF(analyst_classification, ''), classification) != 'false_positive'"
            " GROUP BY target_id, severity")
        out: dict[str, dict[str, int]] = {}
        for r in rows:
            out.setdefault(r["target_id"], _zero_sev())[r["severity"]] = r["n"]
        return out

    def _last_activity(self) -> dict[str, str]:
        rows = self.app.db.query(
            "SELECT target_id, MAX(ended_at) AS m FROM executions WHERE ended_at IS NOT NULL GROUP BY target_id")
        return {r["target_id"]: r["m"] for r in rows if r["m"]}

    def _checked_target_ids(self) -> set[str]:
        """Targets that are 'checked' (G20): at least one COMPLETED run. A failed-only or still-running
        target is NOT checked — it has no coverage, so it must read 'not yet checked', not '0 findings'."""
        rows = self.app.db.query("SELECT DISTINCT target_id FROM executions WHERE status = 'COMPLETED'")
        return {r["target_id"] for r in rows}

    def _is_checked(self, target_id: str) -> bool:
        row = self.app.db.query_one(
            "SELECT 1 FROM executions WHERE target_id = ? AND status = 'COMPLETED' LIMIT 1", (target_id,))
        return row is not None

    def _runs_for_target(self, target_id: str, limit: int | None = None) -> list[dict[str, Any]]:
        sql = ("SELECT run_id, command, profile, status, started_at, ended_at FROM executions"
               " WHERE target_id = ? ORDER BY started_at DESC, run_id DESC")
        params: list[Any] = [target_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        out = []
        for r in self.app.db.query(sql, params):
            out.append({"run_id": r["run_id"], "command": r["command"], "profile": r["profile"],
                        "status": (r["status"] or "").lower(),
                        "started_at": r["started_at"], "ended_at": r["ended_at"]})
        return out

    def _build_model(self, slug: str, target_raw: str) -> dict[str, Any]:
        settings = load_report_settings(user_config_dir=self.app.config.user_config_dir,
                                         engagement_dir=self.app.layout.engagement_dir(slug))
        return ReportBuilder(self.app, settings).build(slug, target_raw)

    @staticmethod
    def _hide_raw_paths(model: dict[str, Any]) -> dict[str, Any]:
        """A raw file name may itself be a secret, so no paths reach the browser before reveal.
        Finding evidence keeps only a count; the evidence index drops its path."""
        findings = model.get("findings", {})
        finding_lists = [g.get("entries", []) for g in findings.get("groups", [])]
        finding_lists += [findings.get("false_positives", []), findings.get("not_reproduced", [])]
        for entries in finding_lists:
            for f in entries:
                for ref in f.get("evidence", []) or []:
                    files = ref.pop("files", None)
                    if files is not None:
                        ref["file_count"] = len(files)
        for e in model.get("evidence", {}).get("entries", []):
            e.pop("path", None)
        # web.screenshots carry a filesystem path to the screenshot evidence FILE, whose name can
        # itself be a secret; drop it (web.resources[].path is a discovered URL path, not a file, so
        # it stays). The author-written description is safe and kept so the UI can list the shot.
        for shot in model.get("web", {}).get("screenshots", []) or []:
            shot.pop("path", None)
        for fam in model.get("enumeration", {}).get("families", []):
            for unit in fam.get("units", []):
                files = unit.pop("evidence", None)
                if files is not None:
                    unit["evidence_count"] = len(files)
        return model

    # -- endpoints ----------------------------------------------------------
    def overview(self) -> dict[str, Any]:
        with self._lock:
            engs = self.app.engagements().list()
            tm = self.app.targets()
            sev_by_target = self._open_severity_counts()
            activity = self._last_activity()
            checked_ids = self._checked_target_ids()
            out = []
            for eng in engs:
                targets = tm.list(eng)
                agg = _zero_sev()
                last = None
                checked = 0
                for t in targets:
                    for s, n in sev_by_target.get(t.id, {}).items():
                        agg[s] += n
                    if t.id in checked_ids:
                        checked += 1
                    when = activity.get(t.id)
                    if when and (last is None or when > last):
                        last = when
                out.append({"slug": eng.slug, "name": eng.name, "targets": len(targets),
                            "checked_targets": checked,
                            "open_findings_by_severity": agg, "last_activity": last})
            return {"engagements": out}

    def engagement_detail(self, slug: str) -> dict[str, Any]:
        with self._lock:
            eng = self._engagement(slug)
            tm = self.app.targets()
            targets = tm.list(eng)
            sev_by_target = self._open_severity_counts()
            cov_open = cov_total = 0
            tlist = []
            all_runs: list[dict[str, Any]] = []
            for t in targets:
                runs = self._runs_for_target(t.id, limit=1)
                last_run = None
                if runs:
                    r = runs[0]
                    last_run = {"run_id": r["run_id"], "command": r["command"],
                                "status": r["status"], "ended_at": r["ended_at"]}
                # coverage is only meaningful for an in-scope target that has been run against
                state = self._scope_state(tm, t)
                checked = self._is_checked(t.id)  # G20: a COMPLETED run, not merely any run row
                if state == "in_scope" and checked:
                    try:
                        cov = self._build_model(eng.slug, t.canonical).get("coverage", {})
                        # coverage.open = module-unit checks still open/stale (engine's own count);
                        # total = one row per module unit (the latest attempt across runs).
                        cov_open += int(cov.get("open", 0))
                        cov_total += sum(len(fam.get("items", [])) for fam in cov.get("families", []))
                    except AiszxError:
                        pass
                tlist.append({
                    "canonical": t.canonical, "kind": t.kind, "status": t.status, "scope": state,
                    "checked": checked,
                    "open_findings_by_severity": sev_by_target.get(t.id, _zero_sev()),
                    "last_run": last_run})
                all_runs.extend(self._runs_for_target(t.id))
            all_runs.sort(key=lambda r: (r["started_at"] or "", r["run_id"]), reverse=True)
            # Scope rules (G27): shown here so an engagement with no active targets can still display
            # and edit its rules — which is exactly when they are first written.
            rules = self.app.scope().rules(eng)
            scope_rules = {
                "includes": [_rule_dict(r) for r in rules if r.action == "include"],
                "excludes": [_rule_dict(r) for r in rules if r.action == "exclude"],
            }
            return {"slug": eng.slug, "name": eng.name, "targets": tlist,
                    # editable metadata (G28), so the edit form can show current values
                    "description": eng.description,
                    "authorisation_ref": eng.authorisation_ref,
                    "valid_from": eng.valid_from, "valid_until": eng.valid_until,
                    "validity": eng.validity(),
                    "max_safety": eng.roe.get("max_safety"),
                    "scope": scope_rules,
                    "coverage_summary": {"open": cov_open, "total": cov_total},
                    "recent_runs": all_runs[:10]}

    def target_report(self, slug: str, target_raw: str) -> dict[str, Any]:
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            tm = self.app.targets()
            model = self._hide_raw_paths(self._build_model(eng.slug, target.canonical))
            # Enrich with the scope tri-state the dashboard renders (critic blocker 3).
            state = self._scope_state(tm, target)
            model.setdefault("scope", {})["state"] = state
            # Target-level "checked" (G17/G20): same meaning everywhere — at least one COMPLETED run.
            model.setdefault("target", {})["checked"] = self._is_checked(target.id)
            ports = model.get("ports", {}).get("entries", [])
            for p in ports:
                # Ports live under an in-scope target; within it they inherit its scope. "checked"
                # means a service was actually identified on the port (otherwise in-scope-not-checked).
                p.setdefault("scope", state if state != "out_of_scope" else "out_of_scope")
                p.setdefault("checked", p.get("service") is not None)
            return model

    def target_findings(self, slug: str, target_raw: str, filters: dict[str, list[str]]) -> dict[str, Any]:
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            model = self._hide_raw_paths(self._build_model(eng.slug, target.canonical))
            findings = model.get("findings", {})
            flat = [f for g in findings.get("groups", []) for f in g.get("entries", [])]

            def keep(f: dict[str, Any]) -> bool:
                for key in ("severity", "confidence", "classification"):
                    wanted = filters.get(key)
                    if wanted and f.get(key) not in wanted:
                        return False
                return True

            chosen = [f for f in flat if keep(f)]
            return {"findings": chosen,
                    "matrix": model.get("scales", {}).get("matrix", {}),
                    "open_count": len(chosen)}

    def target_evidence(self, slug: str, target_raw: str) -> dict[str, Any]:
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            model = self._build_model(eng.slug, target.canonical)
            entries = model.get("evidence", {}).get("entries", [])
            # Report-derived kinds are safe to list with their author-written description; raw kinds
            # (and any sensitive item) are collapsed to kind + count — a filename may itself hold a
            # secret, so no names/paths until the audited reveal (phase 1b).
            report_kinds = {"parsed", "report", "supporting"}
            from_report = []
            raw_counts: dict[str, int] = {}
            for e in entries:
                kind = e.get("kind")
                if kind in report_kinds and not e.get("protected"):
                    from_report.append({"id": e.get("id"), "kind": kind, "sha256": e.get("sha256"),
                                        "size": e.get("size"), "description": e.get("description")})
                else:
                    raw_counts[kind] = raw_counts.get(kind, 0) + 1
            raw_files = [{"id": f"kind_{k}", "kind": k, "count": n, "revealable": True}
                         for k, n in sorted(raw_counts.items())]
            return {"from_report": from_report, "raw_files": raw_files}

    # -- history & compare (parity with `history` and `report compare`) -----
    def target_history(self, slug: str, target_raw: str) -> dict[str, Any]:
        """A target's past runs — the run list `history TARGET` shows. Safe fields only: no workspace
        paths, no per-attempt output (those live in the run detail, redacted)."""
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            store = ExecutionStore(self.app.db)
            runs = []
            for r in store.executions_for_target(target.id):
                runs.append({
                    "run_id": r["run_id"], "command": r["command"], "profile": _profile(r["profile"]),
                    "status": (r["status"] or "").lower(),
                    "started_at": r["started_at"], "ended_at": r["ended_at"],
                    "duration_s": duration_seconds(r["started_at"], r["ended_at"]),
                    # The run's own summary counts; keys depend on the command (G35) — for a scan these
                    # are module-execution states (COMPLETED/FAILED/…), for report {findings, files}, etc.
                    # NOT the per-unit list (that is run-detail's `units`).
                    "summary": json.loads(r["summary_json"] or "{}"),
                    "evidence_count": store.evidence_count(r["id"]),
                })
            return {"engagement": eng.slug, "target": target.canonical, "runs": runs}

    def target_run(self, slug: str, target_raw: str, run_id: str) -> dict[str, Any]:
        """One past run in detail: its modules/units with a redacted one-line outcome. Filesystem
        paths and raw attempt output are deliberately omitted (that is evidence, behind reveal)."""
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            store = ExecutionStore(self.app.db)
            ex = store.find_run(target.id, run_id)
            if ex is None:
                raise NotFound(f"run {run_id!r} not found for {target.canonical}")
            snapshot = json.loads(ex["config_snapshot"] or "{}")
            units = []
            for u in store.units(ex["id"]):
                detail = u["summary"] or u["error_message"] or u["skip_reason"] or ""
                units.append({
                    "module_id": u["module_id"], "unit_key": u["unit_key"], "state": u["state"],
                    "attempts": u["attempt"],
                    "started_at": u["started_at"], "ended_at": u["ended_at"],
                    "duration_s": duration_seconds(u["started_at"], u["ended_at"]),
                    "detail": self._redactor.text(detail),  # summaries/errors are raw -> redact
                })
            return {
                "engagement": eng.slug, "target": target.canonical,
                "run": {
                    "run_id": ex["run_id"], "command": ex["command"], "profile": _profile(ex["profile"]),
                    "status": (ex["status"] or "").lower(),
                    "started_at": ex["started_at"], "ended_at": ex["ended_at"],
                    "duration_s": duration_seconds(ex["started_at"], ex["ended_at"]),
                    "safety_ceiling": snapshot.get("ceiling"),
                    "pinned_address": ex["pinned_address"],
                    "modules": snapshot.get("modules") or [],
                    "evidence_count": store.evidence_count(ex["id"]),
                },
                "units": units,
            }

    def target_compare(self, slug: str, target_raw: str,
                       from_run: str | None = None, to_run: str | None = None) -> dict[str, Any]:
        """What changed between two runs (ports, services, web, findings). Read-only: unlike
        `report compare`, it does NOT write a compare artifact to disk. The whole diff is redacted."""
        from aiszx.reporting.compare import Comparator
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            try:
                result = Comparator(self.app.db, target.id, self.app.config.data_dir).compare(from_run, to_run)
            except LookupError as exc:
                # an unknown run id was named
                raise NotFound(str(exc)) from exc
            except ValueError as exc:
                # only one of from/to was given (give both, or neither)
                raise Conflict(str(exc)) from exc
            except AiszxError as exc:
                raise NotFound(str(exc)) from exc
            result = {"engagement": eng.slug, "target": target.canonical, **result}
            return self._redactor.value(result)

    def report_location(self, slug: str, target_raw: str) -> dict[str, Any]:
        """Where a target's report files live on disk — the stable 'consolidated' latest-view dir the
        CLI writes and prints. Read-only: it lists what is there, it does NOT generate anything
        (report export stays CLI-only). Report files are the sanitised deliverable (report.md/html/json),
        so their names and this workspace path are safe to show — this is the operator's own machine."""
        with self._lock:
            eng = self._engagement(slug)
            target = self._target(eng, target_raw)
            settings = load_report_settings(
                user_config_dir=self.app.config.user_config_dir,
                engagement_dir=self.app.layout.engagement_dir(eng.slug))
            directory = self.app.layout.target_dir(eng.slug, target.slug) / "consolidated"
            ext_to_fmt = {"md": "markdown", "html": "html", "json": "json"}
            files = []
            if directory.is_dir():
                for p in sorted(directory.iterdir()):
                    fmt = ext_to_fmt.get(p.suffix.lstrip("."))
                    if p.is_file() and fmt:
                        st = p.stat()
                        files.append({
                            "name": p.name, "format": fmt, "size": st.st_size,
                            "modified": iso(datetime.fromtimestamp(st.st_mtime, tz=timezone.utc))})
            return {
                "engagement": eng.slug, "target": target.canonical,
                "directory": str(directory),
                "consolidated_enabled": settings.write_consolidated,
                "exists": directory.is_dir(),
                "files": files,
                # The dashboard does not generate reports; this is how to produce them from the terminal.
                "generate_hint": self._report_hint(eng.slug, target.canonical),
            }

    def _report_hint(self, slug: str, target: str) -> str:
        """The exact CLI command that writes this target's report. Names the engagement (-e) always,
        and --data-dir whenever the dashboard is serving a non-default data directory, so copy-pasting
        the hint reaches the same workspace the dashboard is reading — not a fresh default one."""
        default_data = (xdg_data_home(os.environ) / APP_NAME).resolve()
        active_data = Path(self.app.config.data_dir).resolve()
        parts = ["python3", "pentest.py"]
        if active_data != default_data:
            parts += ["--data-dir", shlex.quote(str(active_data))]
        parts += ["-e", shlex.quote(slug), "report", shlex.quote(target)]
        return " ".join(parts)
