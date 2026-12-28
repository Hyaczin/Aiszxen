"""Tests for the deterministic halves of the LLM-agent direction (see
``design/proposals/llm-agent-architecture.md``): the proof-state lifecycle (P3), the Summarizer
and graph-delta feed (P2), and the sandbox policy (P1). All are pure and must stay green without
any external tooling.
"""

from __future__ import annotations

import pytest
from types import SimpleNamespace

from aiszx.assessment.model import CONFIRMED, FALSE_POSITIVE, HYPOTHESIS, MANUAL, POTENTIAL
from aiszx.offensive.proof import (
    PROOF_CONFIRMED,
    PROOF_OPEN,
    PROOF_RULED_OUT,
    is_reportable,
    is_reverifiable,
    proof_state,
    reverify,
)
from aiszx.offensive.sandbox import SandboxPolicy, docker_run_argv, requires_sandbox
from aiszx.offensive.summarize import Summarizer, graph_delta


def _asset(key):
    return SimpleNamespace(id=f"a-{key}", key=key, value={})


def _intent(iid, itype="http_probe", target="http://x/", result=None):
    return SimpleNamespace(id=iid, type=itype, target=target, state="completed", result=result or {})


# -- proof-state lifecycle (P3) -------------------------------------------------

def test_proof_state_maps_classifications():
    assert proof_state(CONFIRMED) == PROOF_CONFIRMED
    assert proof_state(FALSE_POSITIVE) == PROOF_RULED_OUT
    assert proof_state(POTENTIAL) == PROOF_OPEN
    assert proof_state(MANUAL) == PROOF_OPEN
    assert proof_state(HYPOTHESIS) == PROOF_OPEN


def test_proof_state_is_strict_about_what_is_confirmed():
    # Only a directly-observed fact may read as a confirmed vulnerability.
    assert is_reportable(CONFIRMED) is True
    assert is_reportable(POTENTIAL) is False
    assert is_reportable(MANUAL) is False
    assert is_reportable(HYPOTHESIS) is False
    assert is_reportable(FALSE_POSITIVE) is False


def test_reverify_transitions_the_proof_state():
    assert reverify(HYPOTHESIS, re_confirmed=True) == CONFIRMED
    assert reverify(HYPOTHESIS, re_confirmed=False) == FALSE_POSITIVE
    assert reverify(HYPOTHESIS, re_confirmed=None) == HYPOTHESIS
    assert reverify(CONFIRMED, re_confirmed=False) == FALSE_POSITIVE


def test_is_reverifiable_limits_to_bounded_checks():
    assert is_reverifiable("sqli_test") is True
    assert is_reverifiable("credential_validation") is True
    assert is_reverifiable("vuln_scan") is True
    assert is_reverifiable("exploit_run") is False
    assert is_reverifiable("reverse_shell") is False
    assert is_reverifiable("custom_command") is False


def test_custom_poc_is_registered_and_sandbox_gated():
    from aiszx.offensive.models import INTENT_TYPES

    spec = INTENT_TYPES["custom_poc"]
    assert spec.risk == "intrusive"
    assert spec.enabled_setting == "allow_custom_commands"
    assert requires_sandbox("custom_poc") is True


# -- Summarizer + graph delta (P2) ----------------------------------------------

def test_summarizer_compress_truncates_at_a_word_boundary():
    s = Summarizer(max_chars=12)
    assert s.compress("short") == "short"
    out = s.compress("one two three four five")
    assert len(out) <= 12
    assert out.endswith("…")
    assert "\x00" not in out


def test_summarizer_recent_intents_bounds_and_summarises():
    intents = [_intent(f"i{i}", result={"summary": f"summary {i}"}) for i in range(20)]
    lines = Summarizer(recent=3).recent_intents(intents)
    assert len(lines) == 3
    assert "summary 19" in lines[-1]


def test_graph_delta_returns_only_unseen_items():
    assets = [_asset("s1"), _asset("s2"), _asset("s3")]
    intents = [_intent("i1"), _intent("i2")]
    delta = graph_delta(assets, intents, seen_asset_keys={"s1"}, seen_intent_ids={"i2"})
    assert delta["assets"] == ["s2", "s3"]
    assert delta["intents"] == ["i1"]


def test_graph_delta_none_means_first_pass():
    assets = [_asset("s1")]
    intents = [_intent("i1")]
    delta = graph_delta(assets, intents)
    assert delta["assets"] == ["s1"]
    assert delta["intents"] == ["i1"]


# -- sandbox policy (P1) ---------------------------------------------------------

def test_requires_sandbox_only_for_novel_intents():
    assert requires_sandbox("custom_command") is True
    assert requires_sandbox("custom_poc") is True
    assert requires_sandbox("http_probe") is False
    assert requires_sandbox("sqli_test") is False


def test_sandbox_policy_denies_novel_without_sandbox():
    off = SandboxPolicy(sandbox_enabled=False)
    on = SandboxPolicy(sandbox_enabled=True)
    assert off.allows("http_probe") is True
    assert off.allows("custom_command") is False
    assert on.allows("custom_command") is True


# -- wired delta feed ------------------------------------------------------------

def test_summarize_delta_heads_the_full_summary():
    from aiszx.offensive.context import summarize_delta

    task = SimpleNamespace(target_name="app.lab.local", phase="attack", objective="web", goal="g", plan=None)
    text = summarize_delta(task, [], [], [])
    assert "Delta since last plan:" in text
    assert "Target: app.lab.local" in text
    assert "Available intent types" in text


# -- sandbox command builder (P1 runtime) --------------------------------------

def test_docker_run_argv_is_network_restricted_and_readonly():
    argv = docker_run_argv(image="aiszx/sandbox:kali", argv=["id"], proxy=None,
                           scope_host="10.10.10.5", evidence_dir="/ev")
    assert argv[:6] == ["run", "--rm", "--network", "none", "--read-only", "--cap-drop"]
    assert "-v" in argv and "/ev:/evidence:ro" in argv
    assert "SCOPE_HOST=10.10.10.5" in argv
    assert argv[-2:] == ["aiszx/sandbox:kali", "id"]


def test_docker_run_argv_host_network_keeps_localhost_proxy():
    argv = docker_run_argv(image="k", argv=["id"], proxy="http://127.0.0.1:8080",
                           scope_host="h", evidence_dir="/e", network="host")
    assert "--network" in argv and "host" in argv
    assert "HTTP_PROXY=http://127.0.0.1:8080" in argv
    assert "HTTPS_PROXY=http://127.0.0.1:8080" in argv
    assert "ALL_PROXY=http://127.0.0.1:8080" in argv


def test_docker_run_argv_bridge_translates_localhost_proxy():
    argv = docker_run_argv(image="k", argv=["id"], proxy="http://127.0.0.1:8080",
                           scope_host="h", evidence_dir="/e", network="bridge")
    assert "--network" in argv and "bridge" in argv
    assert "--add-host" in argv and "host.docker.internal:host-gateway" in argv
    assert "HTTP_PROXY=http://host.docker.internal:8080" in argv
    assert "HTTPS_PROXY=http://host.docker.internal:8080" in argv
    # lower-case forms for clients that only read those (busybox wget, some scripts)
    assert "http_proxy=http://host.docker.internal:8080" in argv
    assert "https_proxy=http://host.docker.internal:8080" in argv
    assert "all_proxy=http://host.docker.internal:8080" in argv


def test_docker_run_argv_none_drops_proxy():
    argv = docker_run_argv(image="k", argv=["id"], proxy="http://127.0.0.1:8080",
                           scope_host="h", evidence_dir="/e", network="none")
    assert "HTTP_PROXY" not in " ".join(argv)


def test_docker_run_argv_rejects_unknown_network():
    import pytest

    with pytest.raises(ValueError):
        docker_run_argv(image="k", argv=["id"], proxy=None, scope_host="h",
                        evidence_dir="/e", network="bogus")


def test_parse_traffic_lines():
    from aiszx.offensive.traffic import parse_traffic_lines

    text = '{"task_id": "OT-1", "req_hash": "aa", "resp_hash": "bb"}\nnot json\n{"a": 1}\n'
    records = parse_traffic_lines(text)
    assert len(records) == 2
    assert records[0]["task_id"] == "OT-1"
    assert records[1] == {"a": 1}


def test_custom_command_adapter_dispatches_through_sandbox(tmp_path):
    from aiszx.offensive.tools import adapters
    from aiszx.offensive.tools.base import ToolOutcome

    captured: dict[str, object] = {}
    ctx = SimpleNamespace(
        app=SimpleNamespace(config=SimpleNamespace(offensive=SimpleNamespace(
            sandbox=SimpleNamespace(enabled=True, image="aiszx/sandbox:kali", proxy=None, network="none"),
            timeouts={},
        ))),
        artifact_dir=lambda intent: tmp_path,
        read_text=lambda path, limit=0: "",
        run=lambda command, out_dir=None: (
            captured.update(tool=command.tool, argv=list(command.argv))
            or ToolOutcome(status="ok", summary="ran in sandbox")
        ),
    )
    intent = SimpleNamespace(id="I-1", type="custom_command", target="10.10.10.5", payload={"argv": ["id"]})
    outcome = adapters.custom_command(intent, ctx)
    assert outcome.succeeded is True
    assert captured["tool"] == "docker"
    assert captured["argv"][0] == "run"
    assert captured["argv"][-1] == "id"


def test_custom_command_adapter_refuses_without_sandbox():
    from aiszx.offensive.intents import IntentError
    from aiszx.offensive.tools import adapters

    ctx = SimpleNamespace(app=SimpleNamespace(config=SimpleNamespace(offensive=SimpleNamespace(
        sandbox=SimpleNamespace(enabled=False), timeouts={},
    ))))
    intent = SimpleNamespace(id="I-1", target="10.10.10.5", payload={"argv": ["id"]})
    with pytest.raises(IntentError):
        adapters.custom_command(intent, ctx)
