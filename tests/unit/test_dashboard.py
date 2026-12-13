"""Read-only dashboard API: data-access layer and the stdlib HTTP server."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from aiszx.app import AppContext
from aiszx.dashboard.service import DashboardService, NotFound
from aiszx.dashboard.server import serve

pytest.importorskip("jinja2")

TARGET = "10.129.73.247"


@pytest.fixture
def app(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    ctx = AppContext.create(data_dir=tmp_path / "data", config_dir=tmp_path / "cfg")
    ctx.layout.ensure_data_dir()
    ctx.open_db(migrate_schema=True)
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
    }
    out = DashboardService._hide_raw_paths(model)
    ref = out["findings"]["groups"][0]["entries"][0]["evidence"][0]
    assert "files" not in ref and ref["file_count"] == 2
    assert out["findings"]["false_positives"][0]["evidence"][0]["file_count"] == 1
    assert "path" not in out["evidence"]["entries"][0]
    unit = out["enumeration"]["families"][0]["units"][0]
    assert "evidence" not in unit and unit["evidence_count"] == 2


# -- HTTP server ------------------------------------------------------------

def _serve_one(httpd, url: str) -> tuple[int, dict]:
    """Issue one GET from a client thread while the server handles it on THIS (main) thread,
    so the sqlite connection is only ever touched by the thread that created it."""
    captured: dict = {}

    def client():
        try:
            with urllib.request.urlopen(url) as resp:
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
