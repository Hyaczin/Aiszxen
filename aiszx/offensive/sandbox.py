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

import re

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


_NETWORK_FLAGS = {
    "none": ["--network", "none"],
    "host": ["--network", "host"],
    "bridge": ["--network", "bridge", "--add-host", "host.docker.internal:host-gateway"],
}

_LOCAL_PROXY = re.compile(r"^(https?)://(?:127\.0\.0\.1|localhost)(:\d+)?(?:/.*)?$")


def _proxy_target(proxy: str | None, network: str) -> str | None:
    """The proxy URL as seen from inside the container for the given network mode.

    ``none``: no network, so no proxy is advertised. ``bridge``: ``localhost``/``127.0.0.1`` refers
    to the container itself, so the host's proxy is reached via ``host.docker.internal`` (the
    ``--add-host`` entry). ``host``: the container shares the host network, so ``localhost`` works
    unchanged.
    """
    if not proxy:
        return None
    if network == "none":
        return None
    if network == "bridge":
        m = _LOCAL_PROXY.fullmatch(proxy)
        if m:
            return f"{m.group(1)}://host.docker.internal{m.group(2) or ''}"
    return proxy


def docker_run_argv(*, image: str, argv: list[str], proxy: str | None,
                    scope_host: str, evidence_dir: str, network: str = "none") -> list[str]:
    """Build the ``docker run`` argv for an ephemeral, network-restricted, read-only sandbox.

    ``network`` is one of ``none`` (no network; default), ``bridge`` (egress via the recording proxy
    at ``host.docker.internal``) or ``host`` (shares the host network). The container has a read-only
    root, every capability dropped, a scratch ``/tmp``, the evidence directory mounted read-only and
    the in-scope host exported via ``SCOPE_HOST``. It is destroyed (``--rm``) after the run.
    """
    if network not in _NETWORK_FLAGS:
        raise ValueError(f"network must be one of {sorted(_NETWORK_FLAGS)}; got {network!r}")
    args = [
        "run", "--rm",
        *_NETWORK_FLAGS[network],
        "--read-only",
        "--cap-drop", "ALL",
        "--tmpfs", "/tmp:size=512m",
        "-v", f"{evidence_dir}:/evidence:ro",
        "-e", f"SCOPE_HOST={scope_host}",
    ]
    target = _proxy_target(proxy, network)
    if target:
        # Emit both upper- and lower-case: some clients (busybox wget, some scripts) only honour the
        # lower-case form, while others (curl, many SDKs) read upper-case.
        for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
            args += ["-e", f"{name}={target}"]
    args.append(image)
    args.extend(argv)
    return args
