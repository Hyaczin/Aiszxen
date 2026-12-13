"""Background execution of offensive runs for the dashboard.

Model (as agreed): a run executes in a background thread with the runner's ``approve`` callback set
to ``None``. That makes the engine auto-run only the tiers its mode/config already allow and park
every human-tier intent at ``pending_approval``; the loop then breaks to ``waiting_approval`` and the
thread ends. The operator decides over HTTP, and a **resume** starts the next pass, which executes
the now-approved intents. Nothing blocks a thread waiting on a human.

Each run gets its own ``AppContext`` (its own sqlite connection) because connections have thread
affinity; WAL lets the run write while the server reads. One live thread per task.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

from aiszx.app import AppContext
from aiszx.offensive.runner import OffensiveRunner
from aiszx.offensive.store import OffensiveStore

RunnerFactory = Callable[[AppContext], Any]


def _default_runner(app: AppContext) -> OffensiveRunner:
    return OffensiveRunner(app, approve=None)


class RunManager:
    """Owns the background run threads. At most one live thread per task id."""

    def __init__(self, data_dir: Path, config_dir: Path | None, *,
                 runner_factory: RunnerFactory = _default_runner) -> None:
        self._data_dir = data_dir
        self._config_dir = config_dir
        self._factory = runner_factory
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def is_running(self, task_id: str) -> bool:
        with self._lock:
            t = self._threads.get(task_id)
            return bool(t and t.is_alive())

    def start(self, task_id: str) -> None:
        """Spawn a background pass for an existing task. Raises RuntimeError if one is already live."""
        with self._lock:
            existing = self._threads.get(task_id)
            if existing and existing.is_alive():
                raise RuntimeError(f"task {task_id} is already running")
            thread = threading.Thread(target=self._run, args=(task_id,), name=f"run-{task_id}", daemon=True)
            self._threads[task_id] = thread
            thread.start()

    def _run(self, task_id: str) -> None:
        app = AppContext.create(data_dir=self._data_dir, config_dir=self._config_dir)
        try:
            app.open_db()
            store = OffensiveStore(app.db, app.config.data_dir)

            def progress(line: str) -> None:
                try:
                    store.event(task_id, "progress", line)
                except Exception:
                    pass  # a logging failure must never abort the run

            runner = self._factory(app)
            if hasattr(runner, "progress"):
                runner.progress = progress  # route the engine's progress lines into the live event log
            runner.run(task_id)
        finally:
            app.close()

    def join_all(self, timeout: float | None = None) -> None:
        """Test/shutdown helper: wait for live threads to finish."""
        for t in list(self._threads.values()):
            t.join(timeout)
