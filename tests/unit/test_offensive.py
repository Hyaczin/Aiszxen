"""Offensive subsystem: intent types, safety validator, goal-driven planner and store.

These cover the safety-critical pieces that had no tests before: the validator must reject
out-of-scope / metadata / blocked actions, the planner must only propose bounded intents, and
the store must persist the task -> intent -> asset lifecycle (including the budget and
attempt/precondition recording used by the tool adapters).
"""

from __future__ import annotations

import pytest

from aiszx.app import AppContext
from aiszx.core.config import (
    OffensiveBudget,
    OffensiveConfig,
    OffensiveLlmConfig,
    OffensiveMsfrpcConfig,
    OffensiveSandboxConfig,
)
from aiszx.core.errors import AiszxError
from aiszx.offensive.msfrpc import MsfRpcClient
from aiszx.offensive.models import (
    APPROVED,
    AssetCandidate,
    INTENT_COMPLETED,
    INTENT_TYPES,
    IntentCandidate,
    Task,
    new_task_id,
)
from aiszx.offensive.planner import Planner
from aiszx.offensive.runner import OffensiveRunner
from aiszx.offensive.store import OffensiveStore
from aiszx.offensive.techniques import load_techniques
from aiszx.offensive.validator import IntentRejected, IntentValidator


def test_technique_registry_is_modular_and_reusable():
    """Payloads/markers are declarative registry entries, not adapter one-offs."""
    reg = load_techniques()
    assert {"nosqli_auth_bypass", "nosqli_data_dump", "lfi_file_read"} <= set(reg.techniques)

    dump = reg.get("nosqli_data_dump")
    assert dump is not None
    assert dump.detect == "md5_hash"
    assert "'; return '' == '" in dump.payloads

    lfi = reg.get("lfi_file_read")
    assert lfi is not None
    assert lfi.intent == "lfi_test"
    assert "root:x:0:0" in lfi.markers

    nosql = reg.for_intent("nosqli_test")
    assert [t.name for t in nosql] == ["nosqli_auth_bypass", "nosqli_data_dump"]


def test_xxe_and_knowledge_techniques_registered():
    """The web knowledge pack ships as declarative registry entries, not adapter one-offs."""
    reg = load_techniques()
    assert {"xxe_inband", "xxe_oob", "php_filter_chain", "path_traversal_file_read",
            "log_poisoning_lfi", "mail_poisoning_lfi", "phar_deserialization",
            "type_juggling_bypass", "jwt_none_alg", "prototype_pollution_node",
            "blind_xss_oob", "reset_host_poisoning", "rate_limit_header_bypass",
            "git_dir_exposure"} <= set(reg.techniques)

    xxe = reg.for_intent("xxe_test")
    assert [t.name for t in xxe] == ["xxe_inband", "xxe_oob"]
    assert "{CALLBACK}" in reg.get("xxe_oob").payloads[0]
    assert "root:x:0:0" in reg.get("xxe_inband").markers
    assert "AISZX_LOG_MARKER" in reg.get("log_poisoning_lfi").markers


def _config(**overrides) -> OffensiveConfig:
    base = dict(
        enabled=True,
        require_authorisation_ref=True,
        allow_exploitation=False,
        allow_post_exploitation=False,
        allow_kerberoasting=False,
        allow_pass_the_hash=False,
        allow_dcsync=False,
        allow_laps_gmsa_read=False,
        allow_adcs_enrolment=False,
        allow_persistence=False,
        allow_destructive=False,
        allow_bruteforce=False,
        bruteforce_wordlist=None,
        bruteforce_users=("admin", "root"),
        allowed_intent_types=tuple(INTENT_TYPES),
        blocked_intent_types=("persistence",),
        allow_custom_commands=False,
        allow_intrusive_auto=False,
        sandbox=OffensiveSandboxConfig(False, "aiszx/sandbox:kali", None, "none"),
        approval_assisted="all",
        approval_semi_auto_risks=("intrusive", "destructive"),
        approval_auto_risks=(),
        budget=OffensiveBudget(60, 8, 3600, 900, 2, 2),
        timeouts={},
        max_output_bytes=5242880,
        wordlist=None,
        nuclei_templates=None,
        nuclei_severities=("critical", "high", "medium", "low", "info"),
        exploit_modules={},
        lhost=None,
        lport=4444,
        msfrpc=OffensiveMsfrpcConfig("127.0.0.1", 55553, "msf", "aiszxen", 30),
        llm=OffensiveLlmConfig(False, "", "https://api.openai.com/v1", 30, 3, False, "active_noisy", None),
    )
    base.update(overrides)
    return OffensiveConfig(**base)


def _validator(config: OffensiveConfig | None = None) -> IntentValidator:
    return IntentValidator(config or _config(), is_in_scope=lambda host: host in ("10.10.10.5", "app.lab.local"))


# -- validator ---------------------------------------------------------------

def test_validator_accepts_in_scope_http_probe():
    v = _validator()
    candidate = IntentCandidate(type="http_probe", target="http://app.lab.local/", payload={}, rationale="baseline")
    out = v.validate(candidate, mode="assisted")
    assert out.risk == "active_safe"
    assert out.approval_required is True  # assisted mode defaults to approving everything


# -- custom_command (novel, sandbox-gated) --------------------------------------

def test_custom_command_is_rejected_when_disabled_by_default():
    v = _validator()  # allow_custom_commands=False → enabled_setting gate
    candidate = IntentCandidate(type="custom_command", target="10.10.10.5",
                                payload={"argv": ["id"]}, rationale="whoami")
    with pytest.raises(IntentRejected):
        v.validate(candidate, mode="semi_auto")


def test_custom_command_requires_sandbox():
    cfg = _config(allow_custom_commands=True,
                  sandbox=OffensiveSandboxConfig(False, "aiszx/sandbox:kali", None, "none"))
    v = _validator(cfg)
    candidate = IntentCandidate(type="custom_command", target="10.10.10.5",
                                payload={"argv": ["id"]}, rationale="whoami")
    with pytest.raises(IntentRejected) as exc:
        v.validate(candidate, mode="semi_auto")
    assert "sandbox" in str(exc.value)


def test_custom_command_accepted_with_sandbox_and_approval():
    cfg = _config(allow_custom_commands=True,
                  sandbox=OffensiveSandboxConfig(True, "aiszx/sandbox:kali", None, "none"))
    v = _validator(cfg)
    candidate = IntentCandidate(type="custom_command", target="10.10.10.5",
                                payload={"argv": ["id", "-u"], "explanation": "confirm identity"},
                                rationale="whoami")
    out = v.validate(candidate, mode="semi_auto")
    assert out.risk == "intrusive"
    assert out.approval_required is True
    assert out.payload == {"argv": ["id", "-u"], "explanation": "confirm identity"}


def test_custom_command_rejects_shell_metacharacters():
    cfg = _config(allow_custom_commands=True,
                  sandbox=OffensiveSandboxConfig(True, "aiszx/sandbox:kali", None, "none"))
    v = _validator(cfg)
    for argv in (["id; rm -rf /"], ["cat /etc/passwd | grep root"], ["$(whoami)"], ["a b"]):
        candidate = IntentCandidate(type="custom_command", target="10.10.10.5",
                                    payload={"argv": argv}, rationale="r")
        with pytest.raises(IntentRejected):
            v.validate(candidate, mode="semi_auto")


def test_custom_command_is_registered_intrusive_and_sandbox_gated():
    spec = INTENT_TYPES["custom_command"]
    assert spec.risk == "intrusive"
    assert spec.enabled_setting == "allow_custom_commands"


def test_custom_poc_requires_sandbox():
    cfg = _config(allow_custom_commands=True,
                  sandbox=OffensiveSandboxConfig(False, "aiszx/sandbox:kali", None, "none"))
    v = _validator(cfg)
    candidate = IntentCandidate(type="custom_poc", target="10.10.10.5",
                                payload={"argv": ["id"]}, rationale="r")
    with pytest.raises(IntentRejected) as exc:
        v.validate(candidate, mode="semi_auto")
    assert "sandbox" in str(exc.value)


def test_store_record_reverification_and_traffic(services, config, db):
    from aiszx.assessment.model import CONFIRMED, FALSE_POSITIVE, HYPOTHESIS, FindingDraft

    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    task = store.create_task(engagement_id=services["default"].id, target_id=target.id,
                             target_name=target.canonical, goal="g", objective="web", mode="assisted",
                             phase="recon", run_id="run1", run_dir="run1", pinned_address=None,
                             budget={}, owner_pid=None, owner_host=None)
    draft = FindingDraft(rule_id="OFF-X", title="t", severity="medium", confidence="low",
                         classification=HYPOTHESIS, description="d")
    fid, created = store.record_finding(task, draft, intent_id=None)
    assert created is True

    # a positive re-verification closes the proof gap as confirmed
    assert store.record_reverification(fid, re_confirmed=True, note="re-run confirmed") is True
    row = db.query_one("SELECT analyst_classification, analyst_notes FROM findings WHERE id = ?", (fid,))
    assert row["analyst_classification"] == CONFIRMED
    assert "re-run confirmed" in (row["analyst_notes"] or "")

    # a negative re-run rules it out
    store.record_reverification(fid, re_confirmed=False)
    row = db.query_one("SELECT analyst_classification FROM findings WHERE id = ?", (fid,))
    assert row["analyst_classification"] == FALSE_POSITIVE

    # recording-proxy traffic is bound to the task
    tid = store.record_traffic(task.id, intent_id=None, method="GET", url="http://x/",
                               host="x", req_hash="aa", resp_hash="bb")
    assert tid
    trow = db.query_one("SELECT req_hash, resp_hash FROM offensive_traffic WHERE id = ?", (tid,))
    assert (trow["req_hash"], trow["resp_hash"]) == ("aa", "bb")


def test_import_traffic_records(services, config, db):
    import json

    from aiszx.offensive.traffic import import_traffic_records, parse_traffic_lines

    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    task = store.create_task(engagement_id=services["default"].id, target_id=target.id,
                             target_name=target.canonical, goal="g", objective="web", mode="assisted",
                             phase="recon", run_id="run2", run_dir="run2", pinned_address=None,
                             budget={}, owner_pid=None, owner_host=None)

    lines = (
        json.dumps({"task_id": task.id, "method": "GET", "url": "http://x/", "host": "x",
                    "req_hash": "aa", "resp_hash": "bb"})
        + "\n"
        + json.dumps({"req_hash": "aa", "resp_hash": "bb"})  # no task_id -> skipped
        + "\n"
    )
    records = parse_traffic_lines(lines)
    assert len(records) == 2
    assert import_traffic_records(store, records) == 1
    rows = db.query("SELECT req_hash, resp_hash FROM offensive_traffic")
    assert [(r["req_hash"], r["resp_hash"]) for r in rows] == [("aa", "bb")]


def test_validator_rejects_cloud_metadata_host():
    v = _validator()
    candidate = IntentCandidate(type="http_probe", target="http://169.254.169.254/", payload={}, rationale="x")
    with pytest.raises(IntentRejected, match="metadata"):
        v.validate(candidate, mode="auto")


def test_validator_rejects_out_of_scope_target():
    v = _validator()
    candidate = IntentCandidate(type="http_probe", target="http://10.99.99.99/", payload={}, rationale="x")
    with pytest.raises(IntentRejected, match="scope"):
        v.validate(candidate, mode="auto")


def test_validator_blocks_persistence():
    v = _validator()
    candidate = IntentCandidate(type="persistence", target="10.10.10.5", payload={}, rationale="x")
    with pytest.raises(IntentRejected, match="persistence"):
        v.validate(candidate, mode="auto")


def test_validator_rejects_url_with_credentials():
    v = _validator()
    candidate = IntentCandidate(type="http_probe", target="http://user:pass@app.lab.local/", payload={}, rationale="x")
    with pytest.raises(IntentRejected, match="credentials"):
        v.validate(candidate, mode="auto")


def test_validator_blocks_kerberoast_when_disabled():
    v = _validator()
    candidate = IntentCandidate(type="kerberoast", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p"}, rationale="x")
    with pytest.raises(IntentRejected, match="kerberoast"):
        v.validate(candidate, mode="auto")


def test_validator_accepts_kerberoast_when_enabled_and_requires_approval():
    v = _validator(_config(allow_kerberoasting=True))
    candidate = IntentCandidate(type="kerberoast", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_validator_accepts_ad_recon():
    v = _validator()
    candidate = IntentCandidate(type="ad_recon", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy" and out.approval_required is False


def test_validator_blocks_gmsa_read_when_disabled():
    v = _validator()
    candidate = IntentCandidate(type="gmsa_read", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p"},
                                rationale="x")
    with pytest.raises(IntentRejected, match="gmsa_read"):
        v.validate(candidate, mode="auto")


def test_validator_accepts_gmsa_read_when_enabled():
    v = _validator(_config(allow_laps_gmsa_read=True))
    candidate = IntentCandidate(type="gmsa_read", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p",
                                         "account": "svc_gmsa$"},
                                rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_validator_blocks_adcs_enrol_when_disabled():
    v = _validator()
    candidate = IntentCandidate(type="adcs_enrol", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p",
                                         "ca": "corp-CA", "template": "ESC1", "upn": "admin@corp.local"},
                                rationale="x")
    with pytest.raises(IntentRejected, match="adcs_enrol"):
        v.validate(candidate, mode="auto")


def test_validator_accepts_adcs_enrol_when_enabled():
    v = _validator(_config(allow_adcs_enrolment=True))
    candidate = IntentCandidate(type="adcs_enrol", target="10.10.10.5",
                                payload={"domain": "corp.local", "username": "svc", "password": "p",
                                         "ca": "corp-CA", "template": "ESC1", "upn": "admin@corp.local"},
                                rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_ad_secret_pairs_extracts_name_secret_lines():
    from aiszx.offensive.tools.adapters import _ad_secret_pairs

    text = ("LDAP  10.10.10.5  389  LAB.LOCAL  svc_gmsa$  abc123hash\n"
            "PC01$:Sup3rS3cret\n"
            "ignored-line\n")
    pairs = _ad_secret_pairs(text)
    assert ("svc_gmsa$", "abc123hash") in pairs
    assert ("PC01$", "Sup3rS3cret") in pairs


def test_validator_rejects_bad_ntlm_hash():
    v = _validator(_config(allow_pass_the_hash=True))
    candidate = IntentCandidate(type="pass_the_hash", target="10.10.10.5",
                                payload={"username": "u", "hash": "not-a-hash", "command": "whoami"}, rationale="x")
    with pytest.raises(IntentRejected, match="hash"):
        v.validate(candidate, mode="auto")


def test_validator_blocks_rce_command_when_post_exploitation_disabled():
    v = _validator()
    candidate = IntentCandidate(type="rce_command", target="http://app.lab.local/x",
                                payload={"vector": "sqlmap", "command": "id"}, rationale="x")
    with pytest.raises(IntentRejected, match="rce_command"):
        v.validate(candidate, mode="auto")


def test_validator_accepts_rce_command_when_enabled():
    v = _validator(_config(allow_post_exploitation=True))
    candidate = IntentCandidate(type="rce_command", target="http://app.lab.local/x",
                                payload={"vector": "sqlmap", "command": "id"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_validator_accepts_cmd_injection_test():
    v = _validator()
    candidate = IntentCandidate(type="cmd_injection_test", target="http://app.lab.local/search?q=1",
                                payload={}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_xss_test():
    v = _validator()
    candidate = IntentCandidate(type="xss_test", target="http://app.lab.local/search?q=1",
                                payload={"data": "q=1"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_ssti_test():
    v = _validator()
    candidate = IntentCandidate(type="ssti_test", target="http://app.lab.local/search?q=1",
                                payload={"data": "q=1"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_lfi_test():
    v = _validator()
    candidate = IntentCandidate(type="lfi_test", target="http://app.lab.local/page?file=1",
                                payload={}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_ssrf_test():
    v = _validator()
    candidate = IntentCandidate(type="ssrf_test", target="http://app.lab.local/fetch?url=1",
                                payload={}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_xxe_test():
    v = _validator()
    candidate = IntentCandidate(type="xxe_test", target="http://app.lab.local/api/parse",
                                payload={}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_jwt_test():
    v = _validator()
    candidate = IntentCandidate(type="jwt_test", target="http://app.lab.local/admin",
                                payload={}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_validator_accepts_deserialization_test():
    v = _validator()
    candidate = IntentCandidate(type="deserialization_test", target="http://app.lab.local/api",
                                payload={"content_type": "json"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "active_noisy"


def test_wired_knowledge_techniques_have_adapters():
    from aiszx.offensive.models import INTENT_TYPES
    from aiszx.offensive.tools import adapters
    reg = load_techniques()
    knowledge_only = {"mail_poisoning_lfi", "rate_limit_header_bypass"}
    for name, tech in reg.techniques.items():
        if name in knowledge_only:
            continue
        assert tech.intent in INTENT_TYPES, f"technique {name} references unknown intent {tech.intent!r}"
        assert callable(getattr(adapters, tech.intent, None)), f"no adapter for intent {tech.intent!r}"


def test_oob_server_records_hits():
    import urllib.request
    from aiszx.offensive.oob import OobServer
    server = OobServer()
    port = server.start("127.0.0.1", 0)
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/tok123", timeout=5).read()
        assert server.hit("tok123") is True
        assert server.hit("other") is False
    finally:
        server.stop()


def test_validator_accepts_post_recon_when_enabled():
    v = _validator(_config(allow_post_exploitation=True))
    candidate = IntentCandidate(type="post_recon", target="http://app.lab.local/x",
                                payload={"vector": "webshell"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_validator_accepts_local_privesc_check_when_enabled():
    v = _validator(_config(allow_post_exploitation=True))
    candidate = IntentCandidate(type="local_privesc_check", target="http://app.lab.local/x",
                                payload={"vector": "webshell"}, rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_validator_accepts_post_session():
    v = _validator(_config(allow_post_exploitation=True))
    candidate = IntentCandidate(type="post_session", target="10.10.10.5",
                                payload={"module": "post/multi/recon/local_exploit_suggester", "session": "1"},
                                rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_validator_accepts_reverse_shell():
    v = _validator(_config(allow_exploitation=True, lhost="10.10.14.5"))
    candidate = IntentCandidate(type="reverse_shell", target="10.10.10.5",
                                payload={"payload": "linux/x64/meterpreter/reverse_tcp",
                                         "lhost": "10.10.14.5", "lport": 4444},
                                rationale="x")
    out = v.validate(candidate, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_msfrpc_client_login_and_sessions():
    calls = []

    def transport(url, payload, headers, timeout):
        calls.append(payload)
        method = payload["method"]
        if method == "auth.login":
            return {"jsonrpc": "2.0", "result": "token-123", "id": 1}
        if method == "session.list":
            return {"jsonrpc": "2.0", "result": {"1": {"type": "meterpreter", "tunnel_peer": "10.10.10.5:4444"}}, "id": 1}
        return {"jsonrpc": "2.0", "result": {}, "id": 1}

    client = MsfRpcClient(transport=transport)
    assert client.login() == "token-123"
    assert client.list_sessions()["1"]["type"] == "meterpreter"
    assert calls[0]["method"] == "auth.login"


def test_msfrpc_refuses_default_password_on_non_loopback():
    from aiszx.offensive.msfrpc import MsfRpcError, MsfRpcServer
    with pytest.raises(MsfRpcError, match="default password"):
        MsfRpcServer(host="0.0.0.0", password="aiszxen-rpc").start()


def test_store_session_lifecycle(services, config, db):
    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    task = store.create_task(engagement_id=services["default"].id, target_id=target.id,
                             target_name=target.canonical, goal="g", objective="web", mode="assisted",
                             phase="recon", run_id="run-1", run_dir="runs/run-1",
                             pinned_address="10.10.10.5", budget={}, owner_pid=None, owner_host=None)
    rec = store.add_session(task.id, "1", "10.10.10.5", "meterpreter", via=None)
    assert rec.msf_session_id == "1" and rec.kind == "meterpreter"
    assert [s.msf_session_id for s in store.active_sessions(task.id)] == ["1"]
    store.close_session(task.id, "1")
    assert store.active_sessions(task.id) == []


def test_parse_gobuster():
    from aiszx.offensive.tools.adapters import _parse_gobuster

    text = "/admin (Status: 200) [Size: 123]\n/robots.txt (Status: 200)\nnot a path\n"
    assert _parse_gobuster(text) == [
        {"path": "/admin", "status": 200, "size": 123},
        {"path": "/robots.txt", "status": 200, "size": None},
    ]


# -- planner -----------------------------------------------------------------

def _task(**overrides) -> Task:
    fields = dict(
        id=new_task_id(), engagement_id="e", target_id="t", target_name="10.10.10.5",
        goal="g", objective="web", mode="assisted", phase="recon", status="created",
        created_at="2024-01-01T00:00:00Z", updated_at="2024-01-01T00:00:00Z",
        started_at=None, ended_at=None, run_id="run-1", run_dir="runs/run-1",
        owner_pid=None, owner_host=None, pinned_address=None, budget={}, stats={},
        stop_requested=False, stop_reason=None, error=None,
    )
    fields.update(overrides)
    return Task(**fields)


class _FakeStore:
    def __init__(self, assets: list, credentials: list | None = None) -> None:
        self._assets = assets
        self._credentials = credentials or []

    def assets(self, task_id: str) -> list:
        return self._assets

    def credentials_for(self, target_id: str) -> list:
        return self._credentials

    def intents(self, task_id: str) -> list:
        return []

    def findings(self, task_id: str) -> list:
        return []


def test_planner_recon_proposes_web_roots():
    plan = Planner(_config()).plan(_task(phase="recon", objective="web"), _FakeStore([]))
    assert [c.type for c in plan.candidates] == ["port_scan", "http_probe", "http_probe"]
    assert {c.target for c in plan.candidates} == {"10.10.10.5", "http://10.10.10.5/", "https://10.10.10.5/"}


def test_planner_recon_probes_accepted_vhosts():
    plan = Planner(_config()).plan(_task(phase="recon", objective="web", vhosts=["era.htb"]), _FakeStore([]))
    targets = {c.target for c in plan.candidates}
    assert "http://era.htb/" in targets and "https://era.htb/" in targets
    assert "http://10.10.10.5/" in targets  # the pinned IP root is still probed


def test_planner_recon_probes_hostname_target():
    plan = Planner(_config()).plan(_task(phase="recon", objective="web",
                                         target_name="shoppy.htb", pinned_address="10.10.10.5"),
                                   _FakeStore([]))
    targets = {c.target for c in plan.candidates}
    assert "http://shoppy.htb/" in targets and "https://shoppy.htb/" in targets
    assert "http://10.10.10.5/" in targets  # the pinned IP root is still probed


def test_planner_keeps_cross_phase_llm_proposals():
    class FakeLlm:
        enabled = True

        def propose(self, task, context, phase):
            return [
                IntentCandidate(type="lfi_test", target="http://x/?f=1", payload={}, rationale="r", source="llm"),
                IntentCandidate(type="vuln_scan", target="http://x/", payload={}, rationale="r", source="llm"),
            ]

    plan = Planner(_config())
    plan._llm = FakeLlm()
    result = plan.plan(_task(phase="recon", objective="web"), _FakeStore([]))
    types = {c.type for c in result.candidates}
    # cross-phase suggestions are kept; the requires-aware drain executes them when ready
    assert "lfi_test" in types and "vuln_scan" in types


def test_taskplan_roundtrip_and_advance():
    from aiszx.offensive.models import TaskPlan
    plan = TaskPlan.initial("full")
    assert [s.id for s in plan.subgoals] == ["map_surface", "gain_foothold", "escalate_privileges"]
    assert plan.current == "map_surface" and plan.subgoals[0].status == "active"
    restored = TaskPlan.from_dict(plan.to_dict())
    assert restored.current == "map_surface"
    restored.advance()
    assert restored.current == "gain_foothold"
    assert restored.subgoals[0].status == "done" and restored.subgoals[1].status == "active"


def test_llm_parse_requires():
    from aiszx.offensive.llm import LlmProposer
    p = LlmProposer(_config().llm)
    text = ('```json\n[{"type": "sqli_test", "target": "http://x/?a=1", "payload": {}, '
            '"rationale": "r", "confidence": "low", "requires": ["I-abc"]}]\n```')
    cands = p._parse(text)
    assert cands[0].requires == ["I-abc"]


def test_summarize_includes_plan_catalog_and_recent():
    from aiszx.offensive.context import summarize
    from aiszx.offensive.models import TaskPlan
    task = _task(phase="enum", objective="web", plan=TaskPlan.initial("web"))
    text = summarize(task, [], [], [])
    assert "Plan (the active subgoal is marked *)" in text
    assert "Map the web attack surface" in text
    assert "Available intent types" in text and "sqli_test" in text


def test_claim_ready_respects_requires(services, config, db):
    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    task = store.create_task(engagement_id=services["default"].id, target_id=target.id,
                             target_name=target.canonical, goal="g", objective="web", mode="assisted",
                             phase="attack", run_id="run-1", run_dir="runs/run-1",
                             pinned_address="10.10.10.5", budget={}, owner_pid=None, owner_host=None)
    prereq, _ = store.add_intent(task.id, IntentCandidate(type="http_probe", target="http://10.10.10.5/",
                                                          payload={}, rationale="r"), state=APPROVED)
    dep, _ = store.add_intent(task.id, IntentCandidate(type="sqli_test", target="http://10.10.10.5/?a=1",
                                                       payload={}, rationale="r", requires=[prereq.id]),
                              state=APPROVED)
    # prereq is claimable; dep is blocked on prereq, so only prereq is claimed
    claimed = store.claim_ready(task.id, "owner", 10)
    assert [i.id for i in claimed] == [prereq.id]
    # once prereq completes, dep becomes claimable
    store.finish_intent(task.id, prereq.id, state=INTENT_COMPLETED, result={"summary": "ok"})
    claimed = store.claim_ready(task.id, "owner", 10)
    assert [i.id for i in claimed] == [dep.id]


def test_validator_accepts_nosqli_and_vhost():
    v = _validator()
    c = IntentCandidate(type="nosqli_test", target="http://app.lab.local/login",
                        payload={"data": "username=1&password=2"}, rationale="x")
    assert v.validate(c, mode="auto").risk == "active_noisy"
    c2 = IntentCandidate(type="vhost_discovery", target="10.10.10.5",
                         payload={"domain": "shoppy.htb"}, rationale="x")
    assert v.validate(c2, mode="auto").risk == "active_noisy"


def test_nosql_helpers():
    from aiszx.offensive.tools.adapters import _nosql_success, _parse_ffuf, _username_field
    from aiszx.offensive.techniques import load_techniques
    markers = load_techniques().get("nosqli_auth_bypass").error_markers
    assert _username_field([("username", "1"), ("password", "2")]) == "username"
    assert _username_field([("email", "1"), ("pass", "2")]) == "email"
    assert _nosql_success(302, "/admin", "connect.sid=abc", "wrong credentials", markers) is True
    assert _nosql_success(200, None, None, "Wrong Credentials", markers) is False
    assert _nosql_success(200, None, "sid=abc", "welcome back", markers) is True
    assert _parse_ffuf('{"results": [{"host": "mattermost.shoppy.htb", "status": 200, "length": 3122}]}') \
        == [{"host": "mattermost.shoppy.htb", "status": 200, "size": 3122}]


def test_planner_proposes_vhost_discovery_for_hostname():
    plan = Planner(_config()).plan(
        _task(phase="enum", objective="web", target_name="shoppy.htb", pinned_address="10.10.10.5"),
        _FakeStore([]))
    types = {c.type for c in plan.candidates}
    assert "vhost_discovery" in types


def test_validator_accepts_upload_test():
    v = _validator()
    c = IntentCandidate(type="upload_test", target="http://app.lab.local/upload",
                        payload={"field": "avatar", "filename": "aiszx_test.php"}, rationale="x")
    assert v.validate(c, mode="auto").risk == "active_noisy"


def test_extract_forms_detects_file_input():
    from aiszx.offensive.tools.adapters import _extract_forms
    body = '<form action="/upload" method="post"><input type="file" name="avatar"><input type="submit"></form>'
    forms = _extract_forms(body, "http://x/")
    assert forms[0]["file_fields"] == ["avatar"]


def test_dump_helpers():
    from aiszx.offensive.tools.adapters import _dump_success, _extract_hashes
    assert _dump_success('{"username":"josh","password":"6ebcea65320589ca4f2f1ce039975995"}') is True
    assert _dump_success("no hashes here") is False
    recs = _extract_hashes('{"username":"admin","password":"23c6877d9e2b564ef8b32c3a23de27b2"},'
                           '{"username":"josh","password":"6ebcea65320589ca4f2f1ce039975995"}')
    assert [r["hash"] for r in recs] == ["23c6877d9e2b564ef8b32c3a23de27b2", "6ebcea65320589ca4f2f1ce039975995"]


def test_cookie_helper():
    from aiszx.offensive.tools.adapters import _cookie

    class Ctx:
        session_cookies = {"10.10.10.5": "sid=abc"}

    assert _cookie(Ctx(), "10.10.10.5") == "sid=abc"
    assert _cookie(Ctx(), "other.host") is None


def test_best_interpreter_selects_matching_python():
    from aiszx.tools.probes import Interpreter, best_interpreter
    interps = [Interpreter("pyenv", "3.11.11", "/x/3.11.11/bin/python"),
               Interpreter("pyenv", "3.12.1", "/x/3.12.1/bin/python"),
               Interpreter("pyenv", "2.7.18", "/x/2.7.18/bin/python"),
               Interpreter("system", "3.11.2", "/usr/bin/python3")]
    assert best_interpreter(interps, "2.7") == "/x/2.7.18/bin/python"
    assert best_interpreter(interps, ">=3.12") == "/x/3.12.1/bin/python"
    assert best_interpreter(interps, "3") == "/x/3.12.1/bin/python"
    assert best_interpreter(interps, "3.10") is None


def test_extract_nt_hashes():
    from aiszx.offensive.tools.adapters import _extract_nt_hashes
    text = ("Administrator:500:aad3b435b51404eeaad3b435b51404ee:31d6cfe0d16ae931b73c59d7e0c089c0:::\n"
            "josh:1001:aad3b435b51404eeaad3b435b51404ee:5f4dcc3b5aa765d61d8327deb882cf99:::\n")
    hashes = _extract_nt_hashes(text)
    assert [h["hash"] for h in hashes] == ["aad3b435b51404eeaad3b435b51404ee:5f4dcc3b5aa765d61d8327deb882cf99"]


def test_validator_accepts_mimikatz_dump_when_enabled():
    v = _validator(_config(allow_post_exploitation=True))
    c = IntentCandidate(type="mimikatz_dump", target="10.10.10.5",
                        payload={"username": "admin", "password": "p", "domain": "corp.local"}, rationale="x")
    out = v.validate(c, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_windows_privesc_flags():
    from aiszx.offensive.tools.adapters import _windows_privesc_flags
    text = ("Privilege Name  SeImpersonatePrivilege\n"
            "Group Name  BUILTIN\\Administrators\n"
            "AlwaysInstallElevated    REG_DWORD    0x1\n")
    flags = _windows_privesc_flags(text)
    assert "SeImpersonatePrivilege (token impersonation)" in flags
    assert "AlwaysInstallElevated enabled" in flags
    assert "member of BUILTIN\\Administrators" in flags


def test_validator_accepts_hash_crack():
    v = _validator()
    c = IntentCandidate(type="hash_crack", target="10.10.10.5",
                        payload={"hash": "5f4dcc3b5aa765d61d8327deb882cf99", "type": "md5", "username": "admin"},
                        rationale="x")
    out = v.validate(c, mode="auto")
    assert out.risk == "active_safe"


def test_validator_accepts_sqli_dump_when_enabled():
    v = _validator(_config(allow_sqli_dump=True))
    c = IntentCandidate(type="sqli_dump", target="http://app.lab.local/forgot_password.php",
                        payload={"data": "username=admin", "table": "users", "limit": 20}, rationale="x")
    out = v.validate(c, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True
    assert out.payload["table"] == "users" and out.payload["limit"] == 20


def test_validator_rejects_sqli_dump_when_disabled():
    v = _validator()  # allow_sqli_dump defaults False
    c = IntentCandidate(type="sqli_dump", target="http://app.lab.local/forgot_password.php",
                        payload={"data": "username=admin", "table": "users", "limit": 20}, rationale="x")
    with pytest.raises(IntentRejected, match="allow_sqli_dump"):
        v.validate(c, mode="auto")


def test_drop_catch_all_keeps_unique_vhosts():
    from aiszx.offensive.tools.adapters import _drop_catch_all
    found = [{"status": 302, "size": 0} for _ in range(20)] + [{"status": 200, "size": 13560}]
    kept = _drop_catch_all(found)
    assert kept == [{"status": 200, "size": 13560}]


def test_validator_accepts_bcrypt_hash_crack():
    v = _validator()
    c = IntentCandidate(type="hash_crack", target="10.10.10.5",
                        payload={"hash": "$2y$10$Fq8wGXvlM3Le.5LIzmM9weFs9s6W2i1FLg3yrdNGmkIaxo79IBjtK",
                                 "type": "bcrypt", "username": "marcus"},
                        rationale="x")
    out = v.validate(c, mode="auto")
    assert out.risk == "active_safe" and out.payload["type"] == "bcrypt"


def test_validator_accepts_exploit_check_with_cve():
    v = _validator()
    c = IntentCandidate(type="exploit_check", target="10.10.10.5",
                        payload={"cve": "CVE-2024-25641"}, rationale="x")
    out = v.validate(c, mode="auto")
    assert out.risk == "intrusive" and out.payload["cve"] == "CVE-2024-25641"


def test_extract_bcrypt_and_db_creds():
    from aiszx.offensive.tools.adapters import _extract_bcrypt_hashes, _extract_db_creds
    text = ("$database_username = 'cactiuser';\n$database_password = 'cactiuser';\n"
            "$2y$10$Fq8wGXvlM3Le.5LIzmM9weFs9s6W2i1FLg3yrdNGmkIaxo79IBjtK\n")
    assert _extract_db_creds(text) == [{"username": "cactiuser", "password": "cactiuser"}]
    assert _extract_bcrypt_hashes(text)[0]["hash"].startswith("$2y$10$")


def test_hash_crack_cracks_md5(monkeypatch, tmp_path):
    import hashlib as hl
    import types
    from aiszx.offensive.tools import adapters
    wl = tmp_path / "pw.txt"
    wl.write_text("supersecret\n", encoding="utf-8")
    monkeypatch.setattr(adapters, "_password_wordlists", lambda ctx: [wl])
    intent = types.SimpleNamespace(payload={"hash": hl.md5(b"supersecret").hexdigest(),
                                            "type": "md5", "username": "admin"})
    outcome = adapters.hash_crack(intent, None)
    assert outcome.artifacts["cracked"] is True
    creds = [a for a in outcome.assets if a.kind == "credential"]
    assert creds[0].value["password"] == "supersecret"


def test_validator_accepts_ssh_privesc_when_enabled():
    v = _validator(_config(allow_post_exploitation=True))
    c = IntentCandidate(type="ssh_privesc_check", target="10.10.10.5",
                        payload={"username": "deploy", "password": "p"}, rationale="x")
    out = v.validate(c, mode="auto")
    assert out.risk == "intrusive" and out.approval_required is True


def test_linux_privesc_helpers():
    from aiszx.offensive.tools.adapters import _linux_privesc_flags, _strings_16bit, _sudo_binaries
    text = ("uid=1001(deploy) gid=1001(deploy) groups=1001(deploy),998(docker)\n"
            "User deploy may run the following commands on shoppy:\n"
            "    (deploy) /home/deploy/password-manager\n"
            "/usr/bin/find\n"
            "/usr/bin/python3 cap_setuid+ep\n")
    flags = _linux_privesc_flags(text)
    assert "member of the docker group" in flags
    assert "sudo rules found" in flags
    assert _sudo_binaries(text) == ["/home/deploy/password-manager"]
    assert _strings_16bit("Sample\nsu\n/usr/bin/find\n") == ["Sample", "su", "/usr/bin/find"]


def test_planner_probes_content_discovery_endpoints():
    ep = _asset("endpoint", "http://x/login", {"url": "http://x/login", "status": 200, "source": "content_discovery"})
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([ep]))
    types = [c.type for c in plan.candidates if c.target == "http://x/login"]
    assert "http_probe" in types


def test_planner_skips_redirect_endpoints_for_probe():
    ep = _asset("endpoint", "http://x/admin", {"url": "http://x/admin", "status": 302, "source": "content_discovery"})
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([ep]))
    types = [c.type for c in plan.candidates if c.target == "http://x/admin"]
    assert "http_probe" not in types


def test_interesting_skips_static_assets():
    from aiszx.offensive.planner import Planner
    css = _asset("endpoint", "http://x/css", {"url": "http://x/css", "status": 200, "source": "content_discovery"})
    ico = _asset("endpoint", "http://x/favicon.ico", {"url": "http://x/favicon.ico", "status": 200})
    login = _asset("endpoint", "http://x/login", {"url": "http://x/login", "status": 200, "source": "content_discovery"})
    redir = _asset("endpoint", "http://x/admin", {"url": "http://x/admin", "status": 302})
    assert Planner._interesting(css) is False
    assert Planner._interesting(ico) is False
    assert Planner._interesting(redir) is False
    assert Planner._interesting(login) is True


def test_target_repin_changes_address(services, config, db):
    services["scope"].add(services["default"], "10.10.10.0/24")
    services["targets"].add("default", "10.10.10.5")
    result = services["targets"].repin(services["default"], "10.10.10.5", "10.10.10.9")
    assert "10.10.10.9" in result.current_addresses


def test_planner_probes_links_and_session_redirects():
    link = _asset("endpoint", "http://x/search", {"url": "http://x/search", "status": None, "discovered": "link"})
    sess = _asset("session", "session:x", {"host": "x", "cookie": "sid=1", "via": "nosql"})
    redir = _asset("endpoint", "http://x/admin", {"url": "http://x/admin", "status": 302, "source": "content_discovery"})
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([link, sess, redir]))
    types = {c.target: c.type for c in plan.candidates}
    assert types.get("http://x/search") == "http_probe"
    assert types.get("http://x/admin") == "http_probe"


def test_extract_forms_defaults_method_to_get():
    from aiszx.offensive.tools.adapters import _extract_forms
    body = '<form action="/search"><input name="q"></form>'
    forms = _extract_forms(body, "http://x/")
    assert forms[0]["method"] == "GET"


def test_validator_accepts_nosqli_get_method():
    v = _validator()
    c = IntentCandidate(type="nosqli_test", target="http://app.lab.local/search",
                        payload={"data": "username=1", "method": "GET"}, rationale="x")
    out = v.validate(c, mode="auto")
    assert out.payload["method"] == "GET"


def test_validator_accepts_injection_payload_override():
    v = _validator()
    c = IntentCandidate(type="nosqli_test", target="http://app.lab.local/search",
                        payload={"data": "username=1", "method": "GET", "payload": "'; return '' == '"},
                        rationale="x")
    out = v.validate(c, mode="auto")
    assert out.payload["payload"] == "'; return '' == '"

    c2 = IntentCandidate(type="lfi_test", target="http://app.lab.local/page?file=1",
                         payload={"payload": "../../../../etc/passwd"}, rationale="x")
    assert v.validate(c2, mode="auto").payload["payload"] == "../../../../etc/passwd"


def test_validator_rejects_injection_payload_override_with_control_chars():
    v = _validator()
    c = IntentCandidate(type="nosqli_test", target="http://app.lab.local/search",
                        payload={"data": "username=1", "payload": "bad\x00payload"}, rationale="x")
    with pytest.raises(IntentRejected, match="control"):
        v.validate(c, mode="auto")


def test_response_excerpt_is_bounded_and_control_free():
    from aiszx.offensive.tools.adapters import _excerpt

    body = "line1\x00line2\tline3\n" + ("x" * 1000)
    out = _excerpt(body)
    assert len(out) <= 400
    assert "\x00" not in out and "\t" not in out and "\n" not in out
    assert out.startswith("line1 line2 line3")
    assert _excerpt("") == ""


def test_context_summarize_surfaces_response_excerpt():
    from types import SimpleNamespace

    from aiszx.offensive.context import summarize

    task = SimpleNamespace(target_name="app.lab.local", phase="attack", objective="web", goal="g", plan=None)
    intent = SimpleNamespace(type="nosqli_test", target="http://app.lab.local/search", state="completed",
                             result={"summary": "no data dump with the bounded payload set",
                                     "artifacts": {"response_excerpt": "login failed: bad $where"}})
    text = summarize(task, [], [intent], [])
    assert "response: login failed: bad $where" in text


def _asset(kind, key, value):
    from aiszx.offensive.models import Asset
    return Asset(id=f"a-{kind}-{key}", task_id="t", kind=kind, key=key, value=value,
                 source_intent_id=None, confidence="high", sensitive=False,
                 first_seen_at="2024-01-01T00:00:00Z", last_seen_at="2024-01-01T00:00:00Z")


def test_planner_recon_proposes_port_scan():
    plan = Planner(_config()).plan(_task(phase="recon", objective="full"), _FakeStore([]))
    assert plan.candidates[0].type == "port_scan" and plan.candidates[0].target == "10.10.10.5"


def test_planner_enum_proposes_service_enumeration():
    svc = _asset("service", "10.10.10.5:21/tcp",
                 {"host": "10.10.10.5", "port": 21, "protocol": "tcp", "service": "ftp",
                  "product": "vsftpd", "version": "3.0.5"})
    plan = Planner(_config()).plan(_task(phase="enum", objective="full"), _FakeStore([svc]))
    ftp = next(c for c in plan.candidates if c.type == "ftp_enum")
    assert ftp.target == "10.10.10.5:21"


def test_planner_web_objective_filters_service_enum():
    svc = _asset("service", "10.10.10.5:21/tcp",
                 {"host": "10.10.10.5", "port": 21, "protocol": "tcp", "service": "ftp"})
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([svc]))
    assert all(c.type != "ftp_enum" for c in plan.candidates)


def test_extract_forms_and_links():
    from aiszx.offensive.tools.adapters import _extract_forms, _extract_links
    body = ('<html><a href="/login">Login</a><form action="/auth" method="post">'
            '<input name="username"><input type="password" name="password"></form></html>')
    assert _extract_forms(body, "http://era.htb/") == [
        {"url": "http://era.htb/auth", "method": "POST",
         "fields": [{"name": "username"}, {"name": "password"}], "file_fields": []},
    ]
    assert _extract_links(body, "http://era.htb/") == ["http://era.htb/login"]


def test_planner_enum_proposes_form_tests():
    form = _asset("parameter", "form:http://era.htb/auth:post",
                  {"url": "http://era.htb/auth", "method": "POST",
                   "fields": [{"name": "username"}, {"name": "password"}]})
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([form]))
    types = [c.type for c in plan.candidates]
    assert {"sqli_test", "nosqli_test"} <= set(types)
    sqli = next(c for c in plan.candidates if c.type == "sqli_test")
    assert sqli.payload["data"] == "username=1&password=2"


def test_harvest_credentials():
    from aiszx.offensive.tools.adapters import _harvest_credentials
    text = "user: admin\npassword: secret123\nlogin=bob pass=hunter2\nnothing here\n"
    creds = _harvest_credentials(text)
    assert {"username": "admin", "password": "secret123"} in creds
    assert {"username": "bob", "password": "hunter2"} in creds


def test_llm_parse_json_candidates():
    from aiszx.offensive.llm import LlmProposer
    p = LlmProposer(_config().llm)
    text = ('```json\n[{"type": "http_probe", "target": "http://x/", "payload": {}, '
            '"rationale": "r", "confidence": "high"}]\n```')
    cands = p._parse(text)
    assert len(cands) == 1 and cands[0].type == "http_probe" and cands[0].source == "llm"


def test_llm_approver_decide():
    from aiszx.offensive.llm import LlmApprover
    assert LlmApprover._decide("APPROVE — in scope and benign") is True
    assert LlmApprover._decide("DENY — out of scope") is False
    assert LlmApprover._decide("") is False


def test_llm_approver_denies_intrusive_without_calling_llm():
    from aiszx.offensive.llm import LlmApprover
    approver = LlmApprover(_config().llm)
    fake = type("Intent", (), {"risk": "intrusive", "type": "exploit_run", "target": "x",
                               "payload": {}, "rationale": "r"})()
    assert approver.approve(fake) is False  # fails closed before any LLM call


def test_planner_proposes_authenticated_scan_with_credentials():
    wall = _asset("auth_required", "auth:http:http://x/admin",
                  {"service": "http", "url": "http://x/admin", "reason": "HTTP 401"})
    cred = {"protocol": "http", "username": "admin", "password": "secret"}
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([wall], [cred]))
    scan = next(c for c in plan.candidates if c.type == "authenticated_scan")
    assert scan.target == "http://x/admin" and scan.payload["username"] == "admin"


def test_planner_proposes_web_login_for_login_form():
    wall = _asset("auth_required", "auth:http:http://x/login",
                  {"service": "http", "url": "http://x/login", "reason": "login form", "login_form": True})
    cred = {"protocol": "http", "username": "admin", "password": "secret"}
    plan = Planner(_config()).plan(_task(phase="enum", objective="web"), _FakeStore([wall], [cred]))
    login = next(c for c in plan.candidates if c.type == "web_login")
    assert login.target == "http://x/login" and login.payload == {"username": "admin", "password": "secret"}


def test_validator_accepts_web_login():
    v = _validator()
    ok = v.validate(IntentCandidate(type="web_login", target="http://app.lab.local/login",
                                    payload={"username": "admin", "password": "secret"}, rationale="x"), mode="auto")
    assert ok.risk == "active_noisy" and ok.payload == {"username": "admin", "password": "secret"}


def test_login_form_extraction_and_post_body():
    from aiszx.offensive.tools.adapters import _login_form, _form_post_body, _cookie_value
    body = ('<form action="/login.php" method="post">'
            '<input type="text" name="username">'
            '<input type="password" name="password">'
            '<input type="submit" value="Login" name="Login">'
            '<input type="hidden" name="user_token" value="abc123">'
            '</form>')
    form = _login_form(body, "http://x/")
    assert form is not None and form["action"] == "http://x/login.php"
    assert form["hidden"] == {"user_token": "abc123"}
    data = _form_post_body(form, "admin", "secret")
    assert "username=admin" in data and "password=secret" in data and "user_token=abc123" in data
    assert _cookie_value("PHPSESSID=abcd; path=/") == "PHPSESSID=abcd"
    assert _cookie_value(None) is None


def test_store_credential_lifecycle(services, config, db):
    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    assert store.add_credential(target.id, "http", "admin", "secret") is True
    assert store.add_credential(target.id, "http", "admin", "new") is False  # update, not insert
    assert store.credentials_for(target.id) == [{"protocol": "http", "username": "admin", "password": "new"}]
    assert store.remove_credential(target.id, "http", "admin") is True


def test_context_summarize():
    from aiszx.offensive.context import summarize
    assets = [
        _asset("endpoint", "http://x/", {"url": "http://x/", "status": 200}),
        _asset("credential", "credential:ssh:10.10.10.5:admin",
               {"username": "admin", "host": "10.10.10.5", "valid": True}),
    ]
    summary = summarize(_task(), assets, [], [])
    assert "endpoint (1)" in summary and "credential (1)" in summary and "admin" in summary


def test_findings_gate_promotes_confirmed_assets():
    from aiszx.assessment.model import CONFIRMED, HYPOTHESIS
    from aiszx.offensive.findings import drafts_from_assets
    assets = [
        _asset("credential", "credential:ssh:10.10.10.5:admin",
               {"username": "admin", "password": "secret", "host": "10.10.10.5",
                "protocol": "ssh", "valid": True}),
        _asset("vulnerability", "vuln:nuclei:x",
               {"type": "nuclei", "template": "x", "name": "X", "severity": "info",
                "url": "http://x/", "cve": None}),
    ]
    drafts = [d for d, _ in drafts_from_assets(assets)]
    assert drafts[0].classification == CONFIRMED
    assert drafts[1].classification == HYPOTHESIS


def test_findings_gate_promotes_privesc_and_ad_observations():
    from aiszx.assessment.model import POTENTIAL
    from aiszx.offensive.findings import drafts_from_assets
    assets = [
        _asset("privesc", "privesc:10.10.10.5", {"host": "10.10.10.5", "flags": ["sudo rules found"], "sudo": True}),
        _asset("privesc", "privesc:10.10.10.6", {"host": "10.10.10.6", "flags": []}),
        _asset("ad_observation", "ad:10.10.10.5:unconstrained_delegation",
               {"type": "unconstrained_delegation", "host": "10.10.10.5", "account": "DC01$"}),
    ]
    drafts = [d for d, _ in drafts_from_assets(assets)]
    assert len(drafts) == 2  # the empty privesc asset produces no finding
    assert drafts[0].rule_id == "OFF-PRIVESC-001" and drafts[0].classification == POTENTIAL
    assert drafts[1].rule_id == "OFF-AD-001" and drafts[1].classification == POTENTIAL


def test_planner_enum_proposes_service_enum():
    svc = _asset("service", "10.10.10.5:22/tcp",
                 {"host": "10.10.10.5", "port": 22, "protocol": "tcp", "service": "ssh"})
    plan = Planner(_config()).plan(_task(phase="enum", objective="full"), _FakeStore([svc]))
    senum = next(c for c in plan.candidates if c.type == "service_enum")
    assert senum.payload == {"ports": [22]}


def test_planner_attack_proposes_credential_validation():
    svc = _asset("service", "10.10.10.5:445/tcp",
                 {"host": "10.10.10.5", "port": 445, "protocol": "tcp", "service": "microsoft-ds"})
    cred = _asset("credential", "credential:harvested:10.10.10.5:bob",
                  {"username": "bob", "password": "hunter2", "host": "10.10.10.5",
                   "candidate": True, "valid": None})
    plan = Planner(_config()).plan(_task(phase="attack", objective="full"), _FakeStore([svc, cred]))
    cvals = [c for c in plan.candidates if c.type == "credential_validation"]
    assert cvals and all(c.payload["protocol"] == "smb" for c in cvals)


def test_validator_accepts_idor_test_and_requires_query():
    v = _validator()
    ok = v.validate(IntentCandidate(type="idor_test", target="http://app.lab.local/users?id=1",
                                    payload={"parameter": "id"}, rationale="x"), mode="auto")
    assert ok.risk == "active_noisy" and ok.payload == {"parameter": "id"}
    with pytest.raises(IntentRejected, match="query"):
        v.validate(IntentCandidate(type="idor_test", target="http://app.lab.local/users",
                                   payload={}, rationale="x"), mode="auto")


def test_planner_injection_intents_route_by_hint():
    assert set(Planner._injection_intents(["id"], form=False)) == {"sqli_test", "idor_test"}
    assert set(Planner._injection_intents(["file"], form=False)) == {"lfi_test"}
    assert set(Planner._injection_intents(["username", "password"], form=True)) == {"sqli_test", "nosqli_test"}
    assert set(Planner._injection_intents(["something"], form=False)) == {"sqli_test", "xss_test"}
    # IDOR is query-only and NoSQLi is form-only: cross-context hints are filtered out.
    assert "idor_test" not in Planner._injection_intents(["id"], form=True)
    assert "nosqli_test" not in Planner._injection_intents(["user"], form=False)


def test_findings_maps_idor():
    from aiszx.offensive.findings import drafts_from_assets
    drafts = [d for d, _ in drafts_from_assets([
        _asset("vulnerability", "idor:http://x/u", {"type": "idor", "url": "http://x/u", "parameter": "id"})])]
    assert len(drafts) == 1 and drafts[0].rule_id == "OFF-INJ-001"
    assert drafts[0].severity == "medium"
    assert drafts[0].title.startswith("Insecure direct object reference")


# -- store -------------------------------------------------------------------

def test_store_task_intent_asset_lifecycle(services, config, db):
    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)

    task = store.create_task(
        engagement_id=services["default"].id, target_id=target.id, target_name=target.canonical,
        goal="verify web baseline", objective="web", mode="assisted", phase="recon",
        run_id="run-1", run_dir="targets/default/10.10.10.5/runs/run-1",
        pinned_address="10.10.10.5", budget={}, owner_pid=None, owner_host=None,
    )
    assert task.id.startswith("OT-")

    candidate = IntentCandidate(type="http_probe", target="http://10.10.10.5/", payload={},
                                rationale="baseline", confidence="high")
    intent, created = store.add_intent(task.id, candidate, state="approved")
    assert created and intent.type == "http_probe"

    assert store.cost(task.id)["intents"] == 1
    assert store.cost(task.id)["http_probe"] == 1

    store.record_preconditions(intent.id, {"task": task.id, "target": task.target_name})
    store.record_attempt(intent.id, status="ok", summary="HTTP 200", exit_code=0,
                         duration_s=0.1, command=["curl", "http://10.10.10.5/"],
                         stdout_path=None, stderr_path=None, error=None)
    store.add_asset(task.id, AssetCandidate("endpoint", "http://10.10.10.5/",
                                             {"url": "http://10.10.10.5/", "status": 200}),
                    source_intent_id=intent.id)
    store.finish_intent(task.id, intent.id, state="completed",
                        result={"summary": "ok", "facts": {"http.status": {"status": 200}}})

    assert store.get_intent(intent.id).state == "completed"
    assert len(store.assets(task.id)) == 1
    assert [e["event"] for e in store.events(task.id)].count("intent.attempt") == 1


def test_budget_exhausted_is_resumable_not_terminal():
    """Raising the budget and continuing must be possible, so budget_exhausted is not terminal."""
    from aiszx.offensive.models import BUDGET_EXHAUSTED, TERMINAL_TASK_STATES

    assert BUDGET_EXHAUSTED not in TERMINAL_TASK_STATES


def test_cancelled_intent_can_be_reproposed(services, config, db):
    """A system-cancelled intent must not block re-proposal (fingerprint dedup skips it)."""
    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    task = store.create_task(
        engagement_id=services["default"].id, target_id=target.id, target_name=target.canonical,
        goal="g", objective="web", mode="assisted", phase="attack",
        run_id="run-1", run_dir="targets/default/10.10.10.5/runs/run-1",
        pinned_address="10.10.10.5", budget={}, owner_pid=None, owner_host=None,
    )
    candidate = IntentCandidate(type="rce_command", target="http://10.10.10.5/x",
                                payload={"vector": "sqlmap", "command": "id"},
                                rationale="r", confidence="low")
    first, created = store.add_intent(task.id, candidate, state="approved")
    assert created

    store.cancel_open(task.id)  # a budget stop cancels the approved intent before it runs
    assert store.get_intent(first.id).state == "cancelled"

    # After raising the budget, the planner re-proposes the same action; it must not be deduped away.
    again, recreated = store.add_intent(task.id, candidate, state="approved")
    assert recreated and again.id == first.id  # reactivation reuses the same row


# -- runner ------------------------------------------------------------------

@pytest.fixture
def app(config, layout, db):
    ctx = AppContext(config=config, layout=layout, actor="tester")
    ctx._db = db
    return ctx


def _setup_target(app, db) -> None:
    eng, _ = app.engagements().ensure("default")
    app.scope().add(eng, "10.10.10.0/24")
    app.targets().add("default", "10.10.10.5")
    db.execute("UPDATE engagements SET authorisation_ref = 'TEST-123' WHERE id = ?", (eng.id,))


def test_runner_create_task_requires_authorisation_ref(app, db):
    eng, _ = app.engagements().ensure("default")
    app.scope().add(eng, "10.10.10.0/24")
    app.targets().add("default", "10.10.10.5")
    runner = OffensiveRunner(app)
    with pytest.raises(AiszxError, match="authorisation"):
        runner.create_task("default", "10.10.10.5", goal="g", objective="web", mode="assisted")


def test_runner_run_assisted_waits_for_approval(app, config, db):
    _setup_target(app, db)
    runner = OffensiveRunner(app)
    task = runner.create_task("default", "10.10.10.5", goal="map the web app", objective="web", mode="assisted")
    assert task.id.startswith("OT-") and task.pinned_address == "10.10.10.5"
    final = runner.run(task.id)
    assert final.status == "waiting_approval"
    intents = OffensiveStore(db, config.data_dir).intents(task.id)
    assert len(intents) == 3 and {i.type for i in intents} == {"port_scan", "http_probe"}
    assert all(i.state == "pending_approval" for i in intents)


def test_runner_propose_intent_parks_at_approval(app, config, db):
    _setup_target(app, db)
    runner = OffensiveRunner(app)
    task = runner.create_task("default", "10.10.10.5", goal="g", objective="web", mode="assisted")
    candidate = IntentCandidate(type="http_probe", target="http://10.10.10.5/",
                                payload={}, rationale="baseline", confidence="high", source="manual")
    intent = runner.propose_intent(task.id, candidate)
    assert intent.state == "pending_approval"  # assisted -> every action needs a decision
    assert intent.type == "http_probe" and intent.source == "manual"


def test_runner_propose_intent_rejects_out_of_scope(app, config, db):
    _setup_target(app, db)
    runner = OffensiveRunner(app)
    task = runner.create_task("default", "10.10.10.5", goal="g", objective="web", mode="assisted")
    candidate = IntentCandidate(type="http_probe", target="http://10.99.99.99/",
                                payload={}, rationale="baseline", confidence="high", source="manual")
    with pytest.raises(IntentRejected):
        runner.propose_intent(task.id, candidate)


def test_planner_reflect_proposes_alternatives_for_failures():
    from types import SimpleNamespace

    from aiszx.offensive.models import INTENT_FAILED
    from aiszx.offensive.planner import Planner

    failed = [SimpleNamespace(id="I-1", type="sqli_test", target="http://x/?id=1",
                              state=INTENT_FAILED, error_message="timeout", result={})]
    store = SimpleNamespace(intents=lambda task_id, state=None, phase=None, limit=None: failed,
                            assets=lambda task_id: [], findings=lambda task_id: [])
    task = SimpleNamespace(id="t", target_name="x", phase="attack", objective="web", goal="g", plan=None)

    planner = Planner(_config(llm=OffensiveLlmConfig(True, "m", "https://x/v1", 30, 3, False, "active_noisy", None)))
    planner._llm.propose = lambda task, context, phase: [
        IntentCandidate(type="lfi_test", target="http://x/?file=1", payload={},
                        rationale="try LFI instead", confidence="low", source="llm"),
    ]
    plan = planner.reflect(task, store)
    assert [c.type for c in plan.candidates] == ["lfi_test"]


def test_planner_reflect_empty_without_llm():
    from types import SimpleNamespace

    from aiszx.offensive.planner import Planner

    store = SimpleNamespace(intents=lambda task_id, state=None, phase=None, limit=None: [],
                            assets=lambda task_id: [], findings=lambda task_id: [])
    task = SimpleNamespace(id="t", target_name="x", phase="attack", objective="web", goal="g", plan=None)
    planner = Planner(_config())  # LLM disabled by default -> reflect returns empty
    assert planner.reflect(task, store).candidates == []


def test_context_summarize_surfaces_failure_error():
    from types import SimpleNamespace

    from aiszx.offensive.context import summarize

    task = SimpleNamespace(target_name="x", phase="attack", objective="web", goal="g", plan=None)
    intent = SimpleNamespace(type="sqli_test", target="http://x/", state="failed",
                             error_message="connection timed out", result={})
    text = summarize(task, [], [intent], [])
    assert "connection timed out" in text


def test_planner_explore_proposes_novel_action():
    from types import SimpleNamespace

    from aiszx.offensive.planner import Planner

    store = SimpleNamespace(intents=lambda task_id, state=None, phase=None, limit=None: [],
                            assets=lambda task_id: [], findings=lambda task_id: [])
    task = SimpleNamespace(id="t", target_name="x", phase="attack", objective="web", goal="g", plan=None)
    planner = Planner(_config(llm=OffensiveLlmConfig(True, "m", "https://x/v1", 30, 3, False, "active_noisy", None)))
    planner._llm.propose = lambda task, context, phase: [
        IntentCandidate(type="custom_command", target="10.10.10.5", payload={"argv": ["id"]},
                        rationale="explore", confidence="low", source="llm"),
    ]
    plan = planner.explore(task, store)
    assert [c.type for c in plan.candidates] == ["custom_command"]


def test_planner_reverify_reproposes_findings():
    from types import SimpleNamespace

    from aiszx.offensive.planner import Planner

    store = SimpleNamespace(reverifiable_findings=lambda task_id: [
        {"finding_id": "F-1", "type": "sqli_test", "target": "http://x/?id=1", "payload": {}},
    ])
    task = SimpleNamespace(id="t", target_name="x", phase="validation", objective="web", goal="g", plan=None)
    plan = Planner(_config()).reverify(task, store)
    assert len(plan.candidates) == 1
    assert plan.candidates[0].type == "sqli_test" and plan.candidates[0].source == "heuristic"
    assert plan.candidates[0].source_ref == "reverify:F-1"


def test_reverify_ref_helpers_and_fingerprint():
    from aiszx.offensive.models import IntentCandidate, parse_reverify_ref, reverify_ref

    assert reverify_ref("F-1") == "reverify:F-1"
    assert parse_reverify_ref("reverify:F-1") == "F-1"
    assert parse_reverify_ref(None) is None
    assert parse_reverify_ref("something") is None

    base = IntentCandidate(type="sqli_test", target="http://x/?id=1", payload={}, rationale="r")
    reverify = IntentCandidate(type="sqli_test", target="http://x/?id=1", payload={}, rationale="r",
                               source_ref=reverify_ref("F-1"))
    assert base.fingerprint() != reverify.fingerprint()  # re-verification gets its own fingerprint


def test_validator_intrusive_auto_only_when_sandboxed():
    from aiszx.offensive.models import INTENT_TYPES

    spec = INTENT_TYPES["kerberoast"]  # intrusive
    # default: intrusive always requires approval, even in auto mode
    assert _validator(_config(allow_kerberoasting=True)).approval_required(spec, "auto") is True
    # opting in without the sandbox is still gated
    assert _validator(_config(allow_kerberoasting=True, allow_intrusive_auto=True)
                      ).approval_required(spec, "auto") is True
    # opt-in AND sandbox -> auto may proceed on intrusive
    v = _validator(_config(allow_kerberoasting=True, allow_intrusive_auto=True,
                           sandbox=OffensiveSandboxConfig(True, "k", None, "none")))
    assert v.approval_required(spec, "auto") is False
    # destructive stays human-always
    assert v.approval_required(INTENT_TYPES["persistence"], "auto") is True


def test_store_reverifiable_findings(services, config, db):
    from aiszx.assessment.model import HYPOTHESIS, FindingDraft
    from aiszx.offensive.models import IntentCandidate
    from aiszx.offensive.store import OffensiveStore

    services["scope"].add(services["default"], "10.10.10.0/24")
    target = services["targets"].add("default", "10.10.10.5").target
    store = OffensiveStore(db, config.data_dir)
    task = store.create_task(engagement_id=services["default"].id, target_id=target.id,
                             target_name=target.canonical, goal="g", objective="web", mode="assisted",
                             phase="recon", run_id="run4", run_dir="run4", pinned_address=None,
                             budget={}, owner_pid=None, owner_host=None)
    intent, _ = store.add_intent(task.id, IntentCandidate(type="sqli_test", target="http://10.10.10.5/x?id=1",
                                                          payload={}, rationale="r", confidence="low"),
                                 state="completed")
    draft = FindingDraft(rule_id="OFF-X", title="t", severity="medium", confidence="low",
                         classification=HYPOTHESIS, description="d")
    fid, created = store.record_finding(task, draft, intent_id=intent.id)
    assert created
    rows = store.reverifiable_findings(task.id)
    assert rows == [{"finding_id": fid, "type": "sqli_test", "target": "http://10.10.10.5/x?id=1", "payload": {}}]


def test_runner_run_assisted_deny_all_completes(app, config, db):
    _setup_target(app, db)
    runner = OffensiveRunner(app, approve=lambda intent: False)
    task = runner.create_task("default", "10.10.10.5", goal="g", objective="web", mode="assisted")
    final = runner.run(task.id)
    assert final.status == "completed"
    intents = OffensiveStore(db, config.data_dir).intents(task.id)
    assert intents and all(i.state == "denied" for i in intents)


def test_runner_auto_mode_executes_and_records_assets(app, config, db, monkeypatch):
    _setup_target(app, db)
    from aiszx.offensive.tools.base import ToolOutcome

    def fake_execute(intent, ctx):
        # Simulate a successful web probe without touching any tool or the database.
        return ToolOutcome(status="ok", summary="HTTP 200", exit_code=0, duration_s=0.01,
                           assets=[AssetCandidate("endpoint", "http://10.10.10.5/",
                                                  {"url": "http://10.10.10.5/", "status": 200})])

    monkeypatch.setattr("aiszx.offensive.runner.execute", fake_execute)
    runner = OffensiveRunner(app)
    task = runner.create_task("default", "10.10.10.5", goal="map", objective="web", mode="auto")
    final = runner.run(task.id)
    assert final.status == "completed"
    store = OffensiveStore(db, config.data_dir)
    assert len(store.assets(task.id)) == 1
    assert all(i.state == "completed" for i in store.intents(task.id))
