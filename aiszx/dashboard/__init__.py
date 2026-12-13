"""Read-only HTTP API for the engagement dashboard (foundations phase).

A thin, dependency-free layer over the existing engine: it reuses ``ReportBuilder`` (so every
value it serves is already secret-redacted), ``EngagementStore`` and ``TargetManager``. It never
touches raw evidence bytes — raw files are listed by kind and count only; opening them is the
later, audited *reveal* step (phase 1b).

Serves the contract in ``dashboard/contract/API-CONTRACT.md``. The live/approval/Stop phase is not
part of this package yet.
"""

from aiszx.dashboard.service import DashboardService, NotFound
from aiszx.dashboard.live import LiveConflict, LiveNotFound, LiveService
from aiszx.dashboard.server import serve

__all__ = ["DashboardService", "NotFound", "LiveService", "LiveNotFound", "LiveConflict", "serve"]
