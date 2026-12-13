"""Read-only dashboard API: data-access layer and the stdlib HTTP server."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from aiszx.app import AppContext
from aiszx.dashboard.service import Conflict, DashboardService, NotFound
from aiszx.dashboard.live import ALWAYS_GATED_RISKS, LiveService, LiveConflict, LiveNotFound
from aiszx.dashboard.manage import ManageService
from aiszx.dashboard.server import serve
from aiszx.offensive.store import OffensiveStore
from aiszx.offensive.models import INTENT_TYPES, IntentCandidate
from aiszx.offensive.validator import IntentValidator
from aiszx.dashboard.runmanager import RunManager

pytest.importorskip("jinja2")

TARGET = "10.129.73.247"


@pytest.fixture
def app(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    ctx = AppContext.create(data_dir=tmp_path / "data", config_dir=tmp_path / "cfg")
    ctx.layout.ensure_data_dir()
    # Cross-thread like the real `dashboard` command: the server is threaded and serialises DB
    # access with one lock, so handler threads may touch the connection the fixture created.
    ctx.open_db(migrate_schema=True, allow_cross_thread=True)
    eng, _ = ctx.engagements().ensure("default")
    ctx.scope().add(eng, "10.129.0.0/16")
    ctx.targets().add("default", TARGET)
    yield ctx
    ctx.close()


@pytest.fixture
def svc(app) -> DashboardService:
    return DashboardService(app)


# -- data-access layer ------------------------------------------------------

def test_overview_lists_engagement_with_zeroed_severities(svc):
    ov = svc.overview()
    assert len(ov["engagements"]) == 1
    e = ov["engagements"][0]
    assert e["slug"] == "default"
    assert e["targets"] == 1
    assert e["checked_targets"] == 0  # no runs yet
    assert e["open_findings_by_severity"] == {"info": 0, "low": 0, "medium": 0, "high": 0, "critical": 0}
    assert e["last_activity"] is None  # no runs yet


def test_engagement_detail_scope_and_no_runs(svc):
    detail = svc.engagement_detail("default")
    assert detail["slug"] == "default"
    assert len(detail["targets"]) == 1
    t = detail["targets"][0]
    assert t["canonical"] == TARGET
    assert t["scope"] == "in_scope"
    assert t["checked"] is False  # no runs yet
    assert t["last_run"] is None
    assert detail["recent_runs"] == []
    assert detail["coverage_summary"] == {"open": 0, "total": 0}


def _add_execution(app, status: str) -> None:
    eng = app.engagements().find("default")
    target = app.targets().find(eng, TARGET)
    app.db.conn.execute(
        "INSERT INTO executions (id, run_id, engagement_id, target_id, command, profile, status,"
        " config_fingerprint, config_snapshot, framework_version, workspace_path, started_at, ended_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (f"X-{status}", f"R-{status}", eng.id, target.id, "full", "default", status,
         "fp", "{}", "0", f"runs/R-{status}", "2026-12-12T00:00:00Z",
         None if status == "RUNNING" else "2026-12-12T00:10:00Z"))


def test_checked_requires_completed_run_not_just_any_run(svc, app):
    """G20: one definition of checked everywhere — a COMPLETED run, not a failed or running one."""
    _add_execution(app, "FAILED")
    _add_execution(app, "RUNNING")
    assert svc.overview()["engagements"][0]["checked_targets"] == 0
    assert svc.engagement_detail("default")["targets"][0]["checked"] is False
    assert svc.target_report("default", TARGET)["target"]["checked"] is False
    _add_execution(app, "COMPLETED")
    assert svc.overview()["engagements"][0]["checked_targets"] == 1
    assert svc.engagement_detail("default")["targets"][0]["checked"] is True
    assert svc.target_report("default", TARGET)["target"]["checked"] is True


def test_unknown_engagement_raises_not_found(svc):
    with pytest.raises(NotFound):
        svc.engagement_detail("does-not-exist")


def test_unknown_target_raises_not_found(svc):
    with pytest.raises(NotFound):
        svc.target_report("default", "10.0.0.254")


def test_target_report_has_contract_sections_and_scope_state(svc):
    rep = svc.target_report("default", TARGET)
    for key in ("schema_version", "meta", "scope", "target", "ports", "services",
                "findings", "scales", "coverage", "summary"):
        assert key in rep, f"missing contract section {key!r}"
    assert rep["scope"]["state"] == "in_scope"
    # every port entry is enriched with the tri-state scope and a checked flag
    for p in rep["ports"]["entries"]:
        assert p["scope"] in ("in_scope", "out_of_scope", "undecided")
        assert isinstance(p["checked"], bool)


def test_target_findings_filters_and_matrix(svc):
    res = svc.target_findings("default", TARGET, {})
    assert res["open_count"] == 0
    assert res["findings"] == []
    # scales.matrix is a list of per-severity rows (critical -> info), each with confidence columns
    assert isinstance(res["matrix"], list)
    assert {row["severity"] for row in res["matrix"]} == {"info", "low", "medium", "high", "critical"}


def test_target_evidence_splits_report_from_raw(svc):
    ev = svc.target_evidence("default", TARGET)
    assert ev["from_report"] == []
    assert ev["raw_files"] == []  # nothing captured yet, but both keys are always present


def test_hide_raw_paths_strips_names_to_counts():
    """Raw file names (which may themselves be secret) never reach the browser before reveal."""
    model = {
        "findings": {
            "groups": [{"entries": [
                {"id": "F-1", "evidence": [{"run_id": "R1", "files": ["enum/web/git-probe.txt", "a.txt"]}]}]}],
            "false_positives": [{"id": "F-2", "evidence": [{"run_id": "R1", "files": ["secret-name.txt"]}]}],
            "not_reproduced": [],
        },
        "evidence": {"entries": [{"id": "e1", "kind": "raw", "path": "runs/R1/raw/scan.txt"}]},
        "enumeration": {"families": [{"family": "smb", "units": [
            {"module": "smb.enum", "unit": "shares", "evidence": ["enum/smb/shares.txt", "enum/smb/pol.txt"]}]}]},
        # web.screenshots path is a filesystem path to the evidence FILE (G18); web.resources path is
        # a discovered URL path and must be kept.
        "web": {"screenshots": [{"path": "web/shot-admin-token.png", "description": "login page"}],
                "resources": [{"url": "http://h/admin", "path": "/admin", "status_code": 200}]},
    }
    out = DashboardService._hide_raw_paths(model)
    ref = out["findings"]["groups"][0]["entries"][0]["evidence"][0]
    assert "files" not in ref and ref["file_count"] == 2
    assert out["findings"]["false_positives"][0]["evidence"][0]["file_count"] == 1
    assert "path" not in out["evidence"]["entries"][0]
    unit = out["enumeration"]["families"][0]["units"][0]
    assert "evidence" not in unit and unit["evidence_count"] == 2
    # screenshot file path gone, description kept; the URL-path resource is untouched.
    shot = out["web"]["screenshots"][0]
    assert "path" not in shot and shot["description"] == "login page"
    assert out["web"]["resources"][0]["path"] == "/admin"


# -- live phase (read model + stop) -----------------------------------------

def _make_task(app):
    eng = app.engagements().find("default")
    target = app.targets().find(eng, TARGET)
    store = OffensiveStore(app.db, app.config.data_dir)
    return store, store.create_task(
        engagement_id=eng.id, target_id=target.id, target_name=TARGET, goal="map the host",
        objective="enumerate", mode="assisted", phase="recon", run_id="OR-1", run_dir="runs/OR-1",
        pinned_address=TARGET, budget={}, owner_pid=None, owner_host=None)


def test_live_tasks_lists_created_task(app):
    live = LiveService(app)
    assert live.tasks()["tasks"] == []
    _store, task = _make_task(app)
    listed = live.tasks()["tasks"]
    assert len(listed) == 1
    assert listed[0]["task_id"] == task.id
    assert listed[0]["status"] == "created"
    assert listed[0]["active"] is True


def test_live_state_and_events_and_graph(app):
    live = LiveService(app)
    store, task = _make_task(app)
    state = live.state(task.id)
    assert state["phase"] == "recon"
    assert state["pending_approvals"] == 0
    assert state["graph_counts"]["nodes"] >= 1  # the goal node
    assert state["last_event_id"] >= 1          # task.created event
    evs = live.events(task.id, after=0)
    assert any(e["event"] == "task.created" for e in evs["events"])
    assert evs["cursor"] >= 1
    # cursor advances: nothing new after the latest id
    assert live.events(task.id, after=evs["cursor"])["events"] == []
    assert "nodes" in live.graph(task.id) and "edges" in live.graph(task.id)


def test_live_stop_finalises_parked_task_and_rejects_terminal(app):
    live = LiveService(app)
    store, task = _make_task(app)  # 'created', not running in this server
    res = live.stop(task.id, "done for now", "tester")
    # parked (no live loop to observe the flag) -> finalised to stopped here, not left "stopping"
    assert res["stop_requested"] is True and res["status"] == "stopped"
    assert store.get_task(task.id).status == "stopped"
    # already terminal -> cannot be stopped again
    with pytest.raises(LiveConflict):
        live.stop(task.id, "", "tester")


def test_live_stop_running_elsewhere_is_cooperative(app):
    """A 'running' task may have a loop in another process; don't finalise it, just set the flag."""
    live = LiveService(app)
    store, task = _make_task(app)
    store.update_task(task.id, status="running")
    res = live.stop(task.id, "", "tester")
    assert res["status"] == "stopping" and store.stop_requested(task.id) is True
    assert store.get_task(task.id).status == "running"  # left for its own loop to wind down


def test_live_unknown_task_raises(app):
    live = LiveService(app)
    with pytest.raises(LiveNotFound):
        live.state("OT-nope")


def test_live_approvals_empty_is_readonly_view(app):
    live = LiveService(app)
    _store, task = _make_task(app)
    appr = live.approvals(task.id)
    assert appr["pending_total"] == 0
    assert appr["groups"] == []
    assert appr["job_scope"] in ("in_scope", "out_of_scope", "undecided")


# -- live phase (execution: start / resume / decide) ------------------------

class _FakeRunner:
    """Stands in for OffensiveRunner so tests exercise the executor wiring without real tools."""

    def __init__(self, app):
        self.app = app
        self.progress = lambda line: None

    def run(self, task_ref):
        OffensiveStore(self.app.db, self.app.config.data_dir).update_task(task_ref, status="completed")


def _fake_runs(app):
    return RunManager(app.config.data_dir, app.config.user_config_dir, runner_factory=_FakeRunner)


def _type_with_risk(risk: str) -> str:
    for name, spec in INTENT_TYPES.items():
        if spec.risk == risk:
            return name
    raise AssertionError(f"no intent type with risk {risk}")


def _add_pending(store, task_id: str, risk: str, target: str, payload=None):
    cand = IntentCandidate(type=_type_with_risk(risk), target=target, payload=payload or {}, rationale="t")
    intent, _ = store.add_intent(task_id, cand, state="pending_approval")
    return intent


def test_decide_approve_single_resumes(app):
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    intent = _add_pending(store, task.id, "active_noisy", "ftp://10.129.73.247")
    res = live.decide(task.id, [intent.id], "approved", "tester")
    assert res["decided"] == 1 and res["resumed"] is True
    live._runs.join_all(timeout=5)
    assert store.get_intent(intent.id).state == "approved"


def test_decide_denied_does_not_resume(app):
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    intent = _add_pending(store, task.id, "active_noisy", "ftp://10.129.73.247")
    res = live.decide(task.id, [intent.id], "denied", "tester")
    assert res["resumed"] is False
    assert store.get_intent(intent.id).state == "denied"


def test_decide_refused_while_stopping(app):
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    intent = _add_pending(store, task.id, "active_noisy", "ftp://10.129.73.247")
    store.request_stop(task.id, "stopping")
    with pytest.raises(LiveConflict):
        live.decide(task.id, [intent.id], "approved", "tester")


def test_decide_group_caps(app):
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    # intrusive is never grouped
    intrusive = _type_with_risk("intrusive")
    i1, _ = store.add_intent(task.id, IntentCandidate(type=intrusive, target="a", payload={"n": 1}, rationale="t"),
                             state="pending_approval")
    i2, _ = store.add_intent(task.id, IntentCandidate(type=intrusive, target="b", payload={"n": 2}, rationale="t"),
                             state="pending_approval")
    with pytest.raises(LiveConflict):
        live.decide(task.id, [i1.id, i2.id], "approved", "tester")
    # a mixed-type group is refused
    noisy = _add_pending(store, task.id, "active_noisy", "ftp://x")
    with pytest.raises(LiveConflict):
        live.decide(task.id, [i1.id, noisy.id], "approved", "tester")


def test_decide_group_requires_identical_payload(app):
    """Safety (#7): a group must share the TRUE payload, not just type + risk + cap."""
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    same_a = _add_pending(store, task.id, "active_noisy", "http://h/a", payload={"path": "/a"})
    same_b = _add_pending(store, task.id, "active_noisy", "http://h/b", payload={"path": "/a"})
    diff = _add_pending(store, task.id, "active_noisy", "http://h/c", payload={"path": "/other"})
    # identical payload -> allowed
    res = live.decide(task.id, [same_a.id, same_b.id], "denied", "tester")
    assert res["decided"] == 2
    # differing payload -> refused, and nothing recorded for the odd one
    with pytest.raises(LiveConflict):
        live.decide(task.id, [same_a.id, diff.id], "approved", "tester")


def test_approvals_members_carry_scope_and_decisions_are_recorded(app):
    """#8 each pending member carries the task scope; #9 decisions are retrievable for recovery."""
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    # engagement scope is 10.129.0.0/16: an action on that host is in_scope; one aimed at another host
    # is out_of_scope even though the JOB is in scope (G21 — per-action, not per-job).
    intent = _add_pending(store, task.id, "active_noisy", "ftp://10.129.73.247")
    off = _add_pending(store, task.id, "active_noisy", "http://10.200.0.1/x")
    members = {m["intent_id"]: m for g in live.approvals(task.id)["groups"] for m in g["members"]}
    assert members[intent.id]["scope"] == "in_scope"
    assert members[off.id]["scope"] == "out_of_scope"
    live.decide(task.id, [intent.id], "denied", "tester", note="not in scope")
    rec = live.decisions(task.id)["decisions"]
    assert len(rec) == 1
    assert rec[0]["intent_id"] == intent.id and rec[0]["decision"] == "denied"
    assert rec[0]["decided_by"] == "tester" and rec[0]["note"] == "not in scope"


def test_engine_always_gates_intrusive_and_destructive_even_in_auto(app):
    """G26 (safety): the engine's hard floor keeps intrusive/destructive gated in EVERY mode, even
    'auto' with an empty auto_gated_risks. If this ever regresses, auto could run them unattended."""
    v = IntentValidator(app.config.offensive, is_in_scope=lambda _v: True)
    assert app.config.offensive.approval_auto_risks == ()  # default: nothing extra gated under auto
    for name, spec in INTENT_TYPES.items():
        if spec.risk in ("intrusive", "destructive"):
            for mode in ("assisted", "semi_auto", "auto"):
                assert v.approval_required(spec, mode) is True, f"{name} not gated in {mode}"
    # a lower-tier risk really is auto-eligible under auto (so the floor is specific, not blanket)
    lower = next(s for s in INTENT_TYPES.values() if s.risk == "active_noisy")
    assert v.approval_required(lower, "auto") is False


def test_approval_policy_reports_the_hard_floor(app):
    """G26: the exposed policy must carry always_gated_risks so the UI never computes that 'auto' runs
    intrusive/destructive, whatever auto_gated_risks holds."""
    live = LiveService(app, runs=_fake_runs(app))
    pol = live.policy()["approval_policy"]
    assert set(pol["always_gated_risks"]) == set(ALWAYS_GATED_RISKS) == {"intrusive", "destructive"}
    store, task = _make_task(app)
    assert live.state(task.id)["approval_policy"]["always_gated_risks"] == list(ALWAYS_GATED_RISKS)


def test_resume_guards_terminal(app):
    live = LiveService(app, runs=_fake_runs(app))
    store, task = _make_task(app)
    store.update_task(task.id, status="completed")
    with pytest.raises(LiveConflict):
        live.resume(task.id)


def test_start_refused_without_authorisation_ref(app):
    live = LiveService(app, runs=_fake_runs(app))
    with pytest.raises(LiveConflict):  # engagement has no authorisation reference -> client error, not a crash
        live.start("default", TARGET, goal="map it")


def test_start_creates_task_and_runs(app):
    app.engagements().update("default", authorisation_ref="TEST-AUTH-001")
    live = LiveService(app, runs=_fake_runs(app))
    res = live.start("default", TARGET, goal="map it", objective="web", mode="assisted")
    assert res["task_id"].startswith("OT-")
    live._runs.join_all(timeout=5)
    store = OffensiveStore(app.db, app.config.data_dir)
    assert store.get_task(res["task_id"]) is not None


def test_start_rejects_bad_mode(app):
    live = LiveService(app, runs=_fake_runs(app))
    with pytest.raises(LiveConflict):
        live.start("default", TARGET, goal="x", mode="turbo")


# -- HTTP server ------------------------------------------------------------

def _serve_one(httpd, url: str, *, method: str = "GET", body: bytes | None = None,
               headers: dict | None = None) -> tuple[int, dict]:
    """Issue one request from a client thread and let the (threaded) server handle it. The app is
    opened cross-thread and all DB access is serialised by the server's shared lock."""
    captured: dict = {}
    hdrs: dict = {"Content-Type": "application/json"} if body is not None else {}
    if headers is not None:
        hdrs = dict(headers)

    def client():
        req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req) as resp:
                captured["status"] = resp.status
                captured["body"] = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            captured["status"] = exc.code
            try:
                captured["body"] = json.loads(exc.read().decode("utf-8"))
            except Exception:
                captured["body"] = {}

    th = threading.Thread(target=client)
    th.start()
    httpd.handle_request()
    th.join(timeout=5)
    return captured["status"], captured["body"]


def test_http_overview_endpoint(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    try:
        status, body = _serve_one(httpd, f"http://127.0.0.1:{port}/api/engagements")
        assert status == 200
        assert body["engagements"][0]["slug"] == "default"
    finally:
        httpd.server_close()


def test_http_unknown_route_is_404(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    try:
        status, body = _serve_one(httpd, f"http://127.0.0.1:{port}/api/engagements/default/targets/9.9.9.9/report")
        assert status == 404
        assert body == {"error": "not_found"}
    finally:
        httpd.server_close()


def test_http_live_tasks_and_stop(app):
    _store, task = _make_task(app)
    httpd = serve(app, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/tasks")
        assert status == 200 and body["tasks"][0]["task_id"] == task.id
        status, body = _serve_one(httpd, f"{base}/api/tasks/{task.id}/stop",
                                  method="POST", body=b'{"reason": "enough"}')
        # 'created' task is parked (no live loop here), so stop finalises it to stopped
        assert status == 200 and body["stop_requested"] is True and body["status"] == "stopped"
    finally:
        httpd.server_close()
    assert _store.stop_requested(task.id) is True


# -- management writes (CLI/GUI parity, phase 1) ----------------------------

@pytest.fixture
def manage(app) -> ManageService:
    return ManageService(app)


def test_manage_create_engagement_appears_in_overview(manage, svc):
    out = manage.create_engagement({"slug": "acme", "name": "Acme Corp",
                                    "authorisation_ref": "LOA-2026-001"})
    assert out["created"] is True and out["slug"] == "acme"
    assert out["authorisation_ref"] == "LOA-2026-001"
    slugs = {e["slug"] for e in svc.overview()["engagements"]}
    assert slugs == {"default", "acme"}


def test_manage_create_engagement_blank_slug_is_conflict(manage):
    with pytest.raises(LiveConflict):
        manage.create_engagement({"name": "no slug"})


def test_manage_create_engagement_duplicate_is_conflict(manage):
    manage.create_engagement({"slug": "acme"})
    with pytest.raises(LiveConflict):
        manage.create_engagement({"slug": "acme"})


def test_manage_update_engagement_sets_authorisation_ref(manage, app):
    out = manage.update_engagement("default", {"authorisation_ref": "LOA-9"})
    assert out["updated"] is True and out["authorisation_ref"] == "LOA-9"
    # parity: the same value the CLI would have written, read straight from the store
    assert app.engagements().get("default").authorisation_ref == "LOA-9"


def test_manage_update_unknown_engagement_is_not_found(manage):
    with pytest.raises(LiveNotFound):
        manage.update_engagement("ghost", {"name": "x"})


def test_manage_add_target_in_scope(manage, svc):
    inside = manage.add_target("default", {"target": "10.129.1.1"})
    assert inside["added"] is True and inside["in_scope"] is True
    detail = svc.engagement_detail("default")
    canonicals = {t["canonical"] for t in detail["targets"]}
    assert {"10.129.1.1", TARGET} <= canonicals


def test_manage_add_out_of_scope_target_is_refused(manage):
    # parity with the CLI: `target add` refuses an out-of-scope target unless it's added to scope
    with pytest.raises(LiveConflict):
        manage.add_target("default", {"target": "192.0.2.5"})


def test_manage_add_out_of_scope_target_with_add_to_scope(manage):
    # mirrors `target add --scope`: include exactly this target, then it's in scope
    out = manage.add_target("default", {"target": "192.0.2.5", "add_to_scope": True})
    assert out["added"] is True and out["in_scope"] is True


def test_manage_add_target_requires_target(manage):
    with pytest.raises(LiveConflict):
        manage.add_target("default", {})


def test_manage_add_target_unknown_engagement_is_not_found(manage):
    with pytest.raises(LiveNotFound):
        manage.add_target("ghost", {"target": "10.129.1.1"})


def test_manage_archive_target(manage, app):
    manage.add_target("default", {"target": "10.129.1.1"})
    out = manage.archive_target("default", {"target": "10.129.1.1"})
    assert out["archived"] is True


def test_manage_add_then_remove_scope_flips_decision(manage):
    # a value outside the seeded 10.129.0.0/16 starts out of scope
    before = manage.check_scope("default", "198.51.100.10")
    assert before["in_scope"] is False
    manage.add_scope("default", {"value": "198.51.100.0/24"})
    after = manage.check_scope("default", "198.51.100.10")
    assert after["in_scope"] is True
    manage.remove_scope("default", {"value": "198.51.100.0/24"})
    restored = manage.check_scope("default", "198.51.100.10")
    assert restored["in_scope"] is False


def test_manage_add_scope_requires_value(manage):
    with pytest.raises(LiveConflict):
        manage.add_scope("default", {})


def test_manage_check_scope_unknown_engagement_is_not_found(manage):
    with pytest.raises(LiveNotFound):
        manage.check_scope("ghost", "10.129.1.1")


# -- management writes over HTTP (routes wired through the server) -----------

def test_http_create_engagement_and_add_scope_and_target(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements", method="POST",
                                  body=b'{"slug": "acme", "authorisation_ref": "LOA-1"}')
        assert status == 200 and body["created"] is True

        status, body = _serve_one(httpd, f"{base}/api/engagements/acme/scope", method="POST",
                                  body=b'{"value": "203.0.113.0/24"}')
        assert status == 200 and body["added"] is True

        status, body = _serve_one(httpd, f"{base}/api/engagements/acme/scope/check", method="POST",
                                  body=b'{"value": "203.0.113.7"}')
        assert status == 200 and body["in_scope"] is True

        status, body = _serve_one(httpd, f"{base}/api/engagements/acme/targets", method="POST",
                                  body=b'{"target": "203.0.113.7"}')
        assert status == 200 and body["added"] is True and body["in_scope"] is True
    finally:
        httpd.server_close()


def test_http_create_duplicate_engagement_is_409(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, _ = _serve_one(httpd, f"{base}/api/engagements", method="POST",
                               body=b'{"slug": "default"}')
        assert status == 409
    finally:
        httpd.server_close()


def test_http_add_target_unknown_engagement_is_404(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements/ghost/targets", method="POST",
                                  body=b'{"target": "10.129.1.1"}')
        assert status == 404
    finally:
        httpd.server_close()


# -- live output console (phase 2: terminal-in-the-browser) -----------------

def test_live_console_renders_narration_command_and_result(app):
    live = LiveService(app)
    store, task = _make_task(app)  # emits task.created
    store.event(task.id, "progress", "phase: recon")
    store.event(task.id, "intent.attempt", "service scan complete",
                intent_id=None, level="info",
                context={"status": "ok", "exit_code": 0, "duration_s": 1.5,
                         "command": ["nmap", "-Pn", "-sV", TARGET]})
    out = live.console(task.id, after=0)
    streams = [ln["stream"] for ln in out["lines"]]
    texts = [ln["text"] for ln in out["lines"]]
    assert "system" in streams          # task.created -> '· ...'
    assert "phase: recon" in texts      # progress -> verbatim log line
    assert any(t.startswith("$ nmap -Pn -sV ") for t in texts)   # command line
    assert any(t.startswith("->") and "ok" in t and "exit 0" in t and "1.5s" in t for t in texts)
    assert out["cursor"] >= 1


def test_live_console_drops_noise_events(app):
    live = LiveService(app)
    store, task = _make_task(app)
    store.event(task.id, "intent.preconditions", None, context={"foo": "bar"})
    store.event(task.id, "intent.completed", TARGET, level="info")
    # only the task.created system line survives; preconditions and intent-state are console noise
    lines = live.console(task.id, after=0)["lines"]
    assert [ln["stream"] for ln in lines] == ["system"]


def test_live_console_cursor_is_incremental(app):
    live = LiveService(app)
    store, task = _make_task(app)
    first = live.console(task.id, after=0)
    assert first["lines"]  # has the created line
    # nothing new after the cursor
    assert live.console(task.id, after=first["cursor"])["lines"] == []
    # a new event shows up on the next poll, and only that one
    store.event(task.id, "progress", "note: found something")
    nxt = live.console(task.id, after=first["cursor"])
    assert [ln["text"] for ln in nxt["lines"]] == ["note: found something"]


def test_http_console_endpoint(app):
    store, task = _make_task(app)
    store.event(task.id, "progress", "booting tools")
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/tasks/{task.id}/console")
        assert status == 200
        assert any(ln["text"] == "booting tools" for ln in body["lines"])
        assert "cursor" in body
    finally:
        httpd.server_close()


# -- S1: DNS-rebinding / CSRF guard -----------------------------------------

def test_http_rejects_foreign_host(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements",
                                  headers={"Host": "evil.example"})
        assert status == 403 and body["error"] == "forbidden"
    finally:
        httpd.server_close()


def test_http_rejects_cross_origin_post(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements", method="POST",
                                  body=b'{"slug":"x"}',
                                  headers={"Content-Type": "application/json",
                                           "Origin": "https://evil.example"})
        assert status == 403 and body["error"] == "forbidden"
        # and nothing was created
        status, ov = _serve_one(httpd, f"{base}/api/engagements")
        assert status == 200 and {e["slug"] for e in ov["engagements"]} == {"default"}
    finally:
        httpd.server_close()


def test_http_rejects_non_json_post(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements", method="POST",
                                  body=b'slug=x', headers={"Content-Type": "text/plain"})
        assert status == 415
    finally:
        httpd.server_close()


def test_http_same_origin_post_is_allowed(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements", method="POST",
                                  body=b'{"slug":"acme"}',
                                  headers={"Content-Type": "application/json",
                                           "Origin": f"http://127.0.0.1:{port}"})
        assert status == 200 and body["created"] is True
    finally:
        httpd.server_close()


# -- S2: a failed re-pin must not widen scope -------------------------------

def test_manage_repin_rejects_non_ip_without_touching_scope(manage):
    for bad in ("198.51.100.0/24", "other.example"):
        with pytest.raises(LiveConflict):
            manage.repin_target("default", {"target": TARGET, "ip": bad})
    # neither value leaked into scope
    assert manage.check_scope("default", "198.51.100.10")["in_scope"] is False


def test_manage_repin_unknown_target_leaves_scope_untouched(manage):
    with pytest.raises(LiveConflict):
        manage.repin_target("default", {"target": "192.0.2.1", "ip": "198.51.100.5"})
    assert manage.check_scope("default", "198.51.100.5")["in_scope"] is False


def test_manage_repin_valid_adds_scope_and_repins(manage):
    out = manage.repin_target("default", {"target": TARGET, "ip": "203.0.113.50"})
    assert out["repinned"] is True and out["address"] == "203.0.113.50"
    assert manage.check_scope("default", "203.0.113.50")["in_scope"] is True


# -- G28: blanking a field via `clear` --------------------------------------

def test_manage_update_can_blank_authorisation_ref(manage, app):
    manage.update_engagement("default", {"authorisation_ref": "LOA-7"})
    assert app.engagements().get("default").authorisation_ref == "LOA-7"
    manage.update_engagement("default", {"clear": ["authorisation_ref"]})
    assert not app.engagements().get("default").authorisation_ref  # "" or None


# -- G27/G28: engagement detail exposes scope + editable fields -------------

def test_engagement_detail_exposes_scope_and_editable_fields(svc):
    detail = svc.engagement_detail("default")
    for key in ("description", "authorisation_ref", "valid_from", "valid_until", "validity", "max_safety"):
        assert key in detail
    assert detail["validity"] == "active"
    includes = detail["scope"]["includes"]
    assert any(r["value"] == "10.129.0.0/16" and r["action"] == "include" for r in includes)
    assert detail["scope"]["excludes"] == []


# -- S3: no permissive cross-origin mode (dev-cors removed) ------------------

def test_http_rejects_cross_origin_get(app):
    # A same-origin GET sends no Origin; a cross-origin page's fetch does. There is no dev-cors
    # escape hatch any more, so such a read is refused (it used to be allowed with ACAO: *).
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements",
                                  headers={"Origin": "https://evil.example"})
        assert status == 403 and body["error"] == "forbidden"
    finally:
        httpd.server_close()


# -- findings mark + history + compare (parity slice) -----------------------

def _add_finding(app, fid: str = "F-test0001", classification: str = "potential_vulnerability") -> str:
    eng = app.engagements().find("default")
    target = app.targets().find(eng, TARGET)
    app.db.conn.execute(
        "INSERT INTO findings (id, target_id, fingerprint, rule_id, title, description, severity,"
        " confidence, classification, first_seen_at, last_seen_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (fid, target.id, fid + "-fp", "rule.x", "Test finding", "desc", "high",
         "medium", classification, "2026-12-12T00:00:00Z", "2026-12-12T00:00:00Z"))
    app.db.conn.commit()
    return fid


def test_manage_mark_finding_sets_and_clears(manage, app):
    fid = _add_finding(app)
    out = manage.mark_finding(fid, {"classification": "false_positive", "note": "benign"})
    assert out["marked"] is True and out["classification"] == "false_positive"
    assert out["effective_classification"] == "false_positive"
    row = app.db.query_one("SELECT analyst_classification, analyst_notes FROM findings WHERE id = ?", (fid,))
    assert row["analyst_classification"] == "false_positive" and row["analyst_notes"] == "benign"
    # clear -> override dropped, effective falls back to the rule's classification
    cleared = manage.mark_finding(fid, {"classification": "clear"})
    assert cleared["classification"] is None
    assert cleared["effective_classification"] == "potential_vulnerability"


def test_manage_mark_finding_rejects_bad_classification(manage, app):
    fid = _add_finding(app, fid="F-test0002")
    with pytest.raises(LiveConflict):
        manage.mark_finding(fid, {"classification": "nonsense"})


def test_manage_mark_unknown_finding_is_not_found(manage):
    with pytest.raises(LiveNotFound):
        manage.mark_finding("F-nope", {"classification": "false_positive"})


def test_target_history_lists_runs(svc, app):
    assert svc.target_history("default", TARGET)["runs"] == []
    _add_execution(app, "COMPLETED")
    hist = svc.target_history("default", TARGET)
    assert hist["target"] == TARGET
    assert [r["run_id"] for r in hist["runs"]] == ["R-COMPLETED"]
    assert hist["runs"][0]["status"] == "completed" and "duration_s" in hist["runs"][0]
    # no filesystem path leaks into the list
    assert "workspace_path" not in hist["runs"][0]


def test_history_summary_keys_are_command_dependent_and_profile_dash_is_null(svc, app):
    """G35: the per-run count field is `summary` (not `units`) and keeps command-specific keys; a
    report run's profile sentinel '-' is reported as null."""
    eng = app.engagements().find("default")
    target = app.targets().find(eng, TARGET)
    app.db.conn.execute(
        "INSERT INTO executions (id, run_id, engagement_id, target_id, command, profile, status,"
        " config_fingerprint, config_snapshot, framework_version, workspace_path, started_at, ended_at,"
        " summary_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("X-rep", "R-report", eng.id, target.id, "report", "-", "COMPLETED", "fp", "{}", "0",
         "runs/R-report", "2026-12-12T00:00:00Z", "2026-12-12T00:01:00Z", '{"files": 3, "findings": 0}'))
    run = next(r for r in svc.target_history("default", TARGET)["runs"] if r["run_id"] == "R-report")
    assert run["summary"] == {"files": 3, "findings": 0}  # keys passed through, not forced to states
    assert "units" not in run  # the list endpoint no longer uses the misleading name
    assert run["profile"] is None  # '-' sentinel -> null


def test_target_run_detail_and_unknown(svc, app):
    _add_execution(app, "COMPLETED")
    run = svc.target_run("default", TARGET, "R-COMPLETED")
    assert run["run"]["run_id"] == "R-COMPLETED" and run["run"]["status"] == "completed"
    assert run["units"] == []  # none seeded
    assert "workspace_path" not in run["run"]  # path never exposed
    with pytest.raises(NotFound):
        svc.target_run("default", TARGET, "R-nope")


def test_target_compare_returns_redacted_dict(svc, app):
    _add_execution(app, "COMPLETED")
    out = svc.target_compare("default", TARGET)
    assert out["target"] == TARGET and out["engagement"] == "default"


def test_target_compare_unknown_run_is_not_found(svc, app):
    """B2: a named run that does not exist is a 404 (NotFound), not a 500."""
    _add_execution(app, "COMPLETED")
    with pytest.raises(NotFound):
        svc.target_compare("default", TARGET, from_run="no-such-run", to_run="nope-either")


def test_target_compare_one_of_from_to_is_conflict(svc, app):
    """B2: supplying only one of from/to (both or neither required) is a 409 (Conflict), not a 500."""
    _add_execution(app, "COMPLETED")
    with pytest.raises(Conflict):
        svc.target_compare("default", TARGET, from_run="R-COMPLETED")


def test_http_compare_bad_run_maps_to_status(app):
    """B2 over HTTP: unknown run -> 404, one-of-from/to -> 409 (never 500)."""
    _add_execution(app, "COMPLETED")
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, _ = _serve_one(httpd, f"{base}/api/engagements/default/targets/{TARGET}/compare?from=x&to=y")
        assert status == 404
        status, body = _serve_one(httpd, f"{base}/api/engagements/default/targets/{TARGET}/compare?from=R-COMPLETED")
        assert status == 409 and body["error"] == "conflict"
    finally:
        httpd.server_close()


def test_report_hint_names_engagement_and_data_dir(svc, app):
    """B1: generate_hint names -e <slug>, and --data-dir because the test app serves a non-default dir."""
    hint = svc.report_location("default", TARGET)["generate_hint"]
    assert "-e default" in hint
    assert f"report {TARGET}" in hint
    assert "--data-dir" in hint  # app fixture runs on an explicit (non-default) data dir


def test_compare_sample_documents_all_four_categories():
    """G30/G34: the committed worked sample compares all four categories with real entries, and every
    documented list key is present (the frontend renders only keys the contract/sample name)."""
    sample = Path(__file__).resolve().parents[2] / "dashboard" / "contract" / "sample" / "compare.sample.json"
    data = json.loads(sample.read_text(encoding="utf-8"))
    cats = data["categories"]
    assert data["summary"]["compared"] == ["ports", "services", "web", "findings"]
    for name in ("ports", "services", "web", "findings"):
        assert cats[name]["compared"] is True
    # services entries carry the documented service fields; `changed` gives before/after per field
    svc_new = cats["services"]["new"][0]
    assert set(svc_new) == {"service", "name", "product", "version", "extrainfo", "tunnel"}
    svc_changed = cats["services"]["changed"][0]
    assert "version_changed" in svc_changed
    assert all({"before", "after"} == set(v) for v in svc_changed["changes"].values())
    # web: bare-URL lists and the technology/resource lists are all present
    web = cats["web"]
    for key in ("endpoints_new", "endpoints_removed", "endpoints_changed", "technologies_new",
                "technologies_removed", "technologies_changed", "resources_new", "resources_removed"):
        assert web[key], f"web.{key} should have an entry in the worked sample"
    assert all(isinstance(u, str) for u in web["endpoints_new"] + web["resources_new"])
    # findings: changed spans the assessment verdict fields, each before/after
    fch = cats["findings"]["changed"][0]["changes"]
    assert set(fch) <= {"severity", "confidence", "classification"} and fch
    assert all({"before", "after"} == set(v) for v in fch.values())
    # no evidence file name/path is carried: no key named 'evidence'/'files', and findings briefs
    # expose only the documented fields (no 'location'/'path')
    brief = cats["findings"]["new"][0]
    assert set(brief) == {"id", "title", "severity", "confidence", "classification", "where"}


def test_http_mark_finding_endpoint(app):
    fid = _add_finding(app, fid="F-http0001")
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/findings/{fid}/mark", method="POST",
                                  body=b'{"classification":"false_positive"}')
        assert status == 200 and body["marked"] is True
        # and a GET history endpoint is wired
        status, _ = _serve_one(httpd, f"{base}/api/engagements/default/targets/{TARGET}/history")
        assert status == 200
    finally:
        httpd.server_close()


# -- report location (read-only: where the CLI writes report files) ---------

def test_report_location_reports_dir_and_files(svc, app):
    loc = svc.report_location("default", TARGET)
    assert loc["target"] == TARGET
    assert loc["directory"].endswith("consolidated")
    assert "generate_hint" in loc and "report" in loc["generate_hint"]
    # no report files generated yet (the dir may pre-exist as an empty workspace folder)
    assert loc["files"] == []
    # drop a report file where the CLI would write it; the endpoint lists it (no contents)
    from pathlib import Path
    d = Path(loc["directory"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "report.md").write_text("# report", encoding="utf-8")
    again = svc.report_location("default", TARGET)
    assert again["exists"] is True
    names = {f["name"]: f["format"] for f in again["files"]}
    assert names == {"report.md": "markdown"}


def test_http_report_location_endpoint(app):
    httpd = serve(app, host="127.0.0.1", port=0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _serve_one(httpd, f"{base}/api/engagements/default/targets/{TARGET}/report/location")
        assert status == 200 and body["directory"].endswith("consolidated")
    finally:
        httpd.server_close()
