"""Tool execution boundary for offensive intents.

Every adapter describes a :class:`aiszx.modules.base.Command`; this module resolves the tool through
the existing inventory, checks the engagement scope with the existing :class:`ScopeGuard`, and runs it
with :class:`ToolRunner`. No adapter calls ``subprocess`` directly.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aiszx.core.errors import AiszxError
from aiszx.core.timeutil import iso
from aiszx.modules.base import Command
from aiszx.offensive.models import AssetCandidate, Intent, IntentFact, Task
from aiszx.offensive.store import OffensiveStore
from aiszx.orchestrator.orchestrator import inventory_tool_resolver
from aiszx.orchestrator.toolrunner import ScopeGuard, ToolRunner
from aiszx.targets.engagements import Engagement


class ToolError(AiszxError):
    """The adapter could not complete its bounded action."""


class ToolUnavailableError(ToolError):
    pass


class BudgetExceeded(ToolError):
    pass


@dataclass
class ToolOutcome:
    status: str = "ok"                  # ok | failed | timeout | cancelled | scope | unavailable | budget
    summary: str = ""
    exit_code: int | None = None
    duration_s: float = 0.0
    stdout_path: Path | None = None
    stderr_path: Path | None = None
    command: list[str] = field(default_factory=list)
    facts: list[IntentFact] = field(default_factory=list)
    assets: list[AssetCandidate] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    sensitive: bool = False

    @property
    def succeeded(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status, "summary": self.summary, "exit_code": self.exit_code,
            "duration_s": round(self.duration_s, 3), "command": self.command,
            "stdout": str(self.stdout_path) if self.stdout_path else None,
            "stderr": str(self.stderr_path) if self.stderr_path else None,
            "facts": [f.key for f in self.facts],
            "assets": [{"kind": a.kind, "key": a.key} for a in self.assets],
            "limitations": self.limitations, "artifacts": self.artifacts, "error": self.error,
        }


class ToolContext:
    def __init__(self, app, task: Task, engagement: Engagement, store: OffensiveStore, run_dir: Path, *,
                 cancel_event=None, progress=None, policy=None, msfrpc=None,
                 session_cookies: dict[str, str] | None = None) -> None:
        self.app = app
        self.task = task
        self.engagement = engagement
        self.store = store
        self.run_dir = run_dir
        self.cancel = cancel_event
        self.progress = progress or (lambda s: None)
        self.policy = policy  # precomputed scope policy: keeps tool execution off the database
        self.msfrpc = msfrpc  # Metasploit RPC client for session-based intents (may be None)
        self.session_cookies = session_cookies or {}  # host -> session cookie, for authenticated re-entry
        self._resolve = inventory_tool_resolver(app)
        self._resolutions: dict[str, Any] = {}

    def resolve(self, name: str):
        if name not in self._resolutions:
            self._resolutions[name] = self._resolve([name]).get(name)
        return self._resolutions[name]

    def launch(self, name: str) -> list[str]:
        res = self.resolve(name)
        if res is None or res.status != "ok" or not res.launch:
            why = res.problem if res else "not in the tool registry"
            raise ToolUnavailableError(f"tool '{name}' is unavailable ({res.status if res else 'unknown'}: {why}); "
                                       "see `tools missing`")
        return list(res.launch)

    def run(self, command: Command, *, out_dir: Path) -> ToolOutcome:
        # The action budget is enforced by the runner's loop; ``run`` itself stays off the database so
        # it can execute on a worker thread.
        try:
            launch = self.launch(command.tool)
        except ToolUnavailableError as exc:
            return ToolOutcome(status="unavailable", summary=str(exc), error=str(exc))
        pinned: dict[str, list[str]] = {}
        for target in command.targets:
            raw = str(target)
            if raw and "/" not in raw and raw != self.task.target_name and self.task.pinned_address:
                # A URL hostname (including a vhost) must use the address that was preflighted for the target.
                pinned.setdefault(raw, [self.task.pinned_address])
        guard = ScopeGuard(self.policy or self.app.scope().policy(self.engagement), self.engagement,
                           self._resolver, pinned)
        runner = ToolRunner(guard, {command.tool: launch}, self.cancel_event(),
                            kill_grace=self.app.config.orchestrator.kill_grace_seconds)
        out_dir.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        try:
            result = runner.run(command, out_dir, self._timeout(command))
        except Exception as exc:
            from aiszx.orchestrator.toolrunner import ScopeViolation
            if isinstance(exc, ScopeViolation):
                return ToolOutcome(status="scope", summary=str(exc), error=str(exc),
                                   duration_s=time.monotonic() - started)
            raise
        status = "ok"
        error = result.error
        if result.cancelled:
            status, error = "cancelled", "cancelled by operator"
        elif result.timed_out:
            status, error = "timeout", f"{command.label} exceeded its timeout"
        elif result.error:
            status = "unavailable" if "No such file" in result.error else "failed"
        elif result.exit_code not in (command.ok_exit_codes or (0,)):
            status, error = "failed", f"exit code {result.exit_code}"
        return ToolOutcome(
            status=status, summary=error or (f"{command.label} completed" if status == "ok" else ""),
            exit_code=result.exit_code, duration_s=result.duration_s,
            stdout_path=result.stdout_path, stderr_path=result.stderr_path,
            command=result.argv_redacted, error=error,
        )

    def _timeout(self, command: Command) -> int:
        return command.timeout or self.app.config.offensive.timeouts.get(self.task.phase, 60)

    def cancel_event(self):
        import threading
        return self.cancel or threading.Event()

    def _resolver(self, hostname: str) -> list[str]:
        from aiszx.targets import resolver
        return resolver.resolve_host(hostname)

    def cost(self) -> dict[str, int]:
        return self.store.cost(self.task.id)

    def read_text(self, path: Path | None, limit: int) -> str:
        if path is None:
            return ""
        try:
            with path.open("rb") as fh:
                return fh.read(limit).decode("utf-8", errors="replace")
        except OSError:
            return ""

    def artifact_dir(self, intent: Intent) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in intent.id)
        return self.run_dir / "intents" / safe

    def record(self, intent: Intent, outcome: ToolOutcome) -> None:
        self.store.record_attempt(intent.id, status=outcome.status, summary=outcome.summary,
                                  exit_code=outcome.exit_code, duration_s=outcome.duration_s,
                                  command=outcome.command, stdout_path=_rel(outcome.stdout_path, self.run_dir),
                                  stderr_path=_rel(outcome.stderr_path, self.run_dir),
                                  error=outcome.error)

    def record_context(self, intent: Intent) -> None:
        """Persist the exact preconditions so a finding can be explained later."""
        self.store.record_preconditions(intent.id, {
            "task": self.task.id, "target": self.task.target_name, "pinned_address": self.task.pinned_address,
            "engagement": self.engagement.slug, "engagement_validity": self.engagement.validity(),
            "authorisation_ref": self.engagement.authorisation_ref, "roe": self.engagement.roe,
            "at": iso(), "intent": intent.id, "phase": self.task.phase,
        })


def _rel(path: Path | None, root: Path) -> str | None:
    if path is None:
        return None
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def parse_json_lines(text: str) -> list[dict[str, Any]]:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out
