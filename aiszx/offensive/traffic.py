"""Pure helpers for recording-proxy traffic evidence.

The mitmproxy addon (``contrib/mitmproxy-record/mitm_record.py``) captures request/response pairs
and emits them as JSON Lines; these helpers parse those lines and write them into the store's
``offensive_traffic`` table via :meth:`OffensiveStore.record_traffic`. The parsing is pure so it is
unit-testable without a proxy or a database.
"""

from __future__ import annotations

import json
from typing import Any

_REQUIRED = ("task_id", "req_hash", "resp_hash")


def parse_traffic_lines(text: str) -> list[dict[str, Any]]:
    """Parse JSON Lines produced by the mitmproxy addon into traffic records."""
    out: list[dict[str, Any]] = []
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


def import_traffic_records(store, records) -> int:
    """Write parsed traffic records into the store's ``offensive_traffic`` table.

    Records missing a ``task_id`` or either hash are skipped (the addon may have emitted them without
    a bound task). Returns the number of records written.
    """
    written = 0
    for rec in records:
        if not isinstance(rec, dict) or not all(rec.get(k) for k in _REQUIRED):
            continue
        store.record_traffic(
            str(rec["task_id"]),
            intent_id=rec.get("intent_id"),
            method=str(rec.get("method") or ""),
            url=str(rec.get("url") or ""),
            host=str(rec.get("host") or ""),
            req_hash=str(rec["req_hash"]),
            resp_hash=str(rec["resp_hash"]),
        )
        written += 1
    return written
