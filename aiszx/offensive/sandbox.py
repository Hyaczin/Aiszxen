"""Deterministic sandbox policy: the gate that decides whether a *novel* action may run.

The deterministic planner only ever proposes catalogued intents (known, pre-approved argv shapes).
The LLM, when enabled, may propose free-form ``custom_command``/``custom_poc`` actions whose argv
is supplied by the model rather than a fixed catalogue shape. Those novel actions are the only
ones that need a sandbox: if no sandbox runtime is configured, they must be denied outright — the
harness never escalates an unsandboxable command to the host.

This module is the pure decision layer. The Docker/Kali sandbox runner and the recording MITM
proxy that would *execute* a novel intent are the remaining infrastructure (see
``design/proposals/llm-agent-architecture.md`` §5.4); until they land, this policy is what keeps a
novel intent from ever running.
"""

from __future__ import annotations

#: Intent types whose argv is supplied by the LLM/operator rather than a fixed catalogue shape.
NOVEL_INTENT_TYPES = ("custom_command", "custom_poc")


def requires_sandbox(intent_type: str) -> bool:
    """Whether an intent's command is novel (not a pre-approved catalogue argv) and needs a sandbox."""
    return intent_type in NOVEL_INTENT_TYPES


class SandboxPolicy:
    """Pure decision: may an intent run given whether a sandbox runtime is present?"""

    def __init__(self, *, sandbox_enabled: bool) -> None:
        self.sandbox_enabled = bool(sandbox_enabled)

    def allows(self, intent_type: str) -> bool:
        """True when the intent may run under the current sandbox posture.

        Novel intents are denied unless a sandbox is available; catalogue intents are unaffected.
        """
        if requires_sandbox(intent_type):
            return self.sandbox_enabled
        return True


def docker_run_argv(*, image: str, argv: list[str], proxy: str | None,
                    scope_host: str, evidence_dir: str) -> list[str]:
    """Build the ``docker run`` argv for an ephemeral, network-restricted, read-only sandbox.

    The container has no network of its own (``--network none``), a read-only root, every capability
    dropped, a scratch ``/tmp``, the evidence directory mounted read-only, and the in-scope host
    exported via ``SCOPE_HOST``. When a recording proxy is configured, egress is pointed at it so
    traffic can be captured and bound to the intent. This is the deterministic shape the sandbox
    runner executes; the container is destroyed (``--rm``) after the run.
    """
    args = [
        "run", "--rm",
        "--network", "none",
        "--read-only",
        "--cap-drop", "ALL",
        "--tmpfs", "/tmp:size=512m",
        "-v", f"{evidence_dir}:/evidence:ro",
        "-e", f"SCOPE_HOST={scope_host}",
    ]
    if proxy:
        args += ["-e", f"HTTP_PROXY={proxy}", "-e", f"HTTPS_PROXY={proxy}", "-e", f"ALL_PROXY={proxy}"]
    args.append(image)
    args.extend(argv)
    return args
