"""mitmproxy addon: hash captured request/response pairs and emit them as JSON Lines.

Self-contained (imports only stdlib + mitmproxy) so it runs under the system ``mitmdump`` without
importing Aiszxen. One JSON object per request/response pair:

    {"task_id": "...", "intent_id": "...", "method": "GET", "url": "...",
     "host": "...", "req_hash": "<sha256>", "resp_hash": "<sha256>"}

Usage:

    export AISZX_TASK_ID=OT-...          # required: the offensive task to bind traffic to
    export AISZX_INTENT_ID=I-...         # optional: the specific intent
    export AISZX_CAPTURE_FILE=/path/traffic.jsonl   # optional; lines are also printed to stdout

    mitmdump -s contrib/mitmproxy-record/mitm_record.py --listen-port 8080

After the run, import the capture into Aiszxen with ``import_traffic.py``.
"""

from __future__ import annotations

import hashlib
import json
import os

from mitmproxy import http


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _request_bytes(req) -> bytes:
    """A canonical byte representation of the request (start line + headers + body)."""
    head = f"{req.method} {req.pretty_url}\n{req.headers}".encode("utf-8", "replace")
    return head + b"\n\n" + (req.raw_content or b"")


class RecordTraffic:
    def response(self, flow: http.HTTPFlow) -> None:
        req = flow.request
        resp = flow.response
        if resp is None:
            return
        record = {
            "task_id": os.environ.get("AISZX_TASK_ID", ""),
            "intent_id": os.environ.get("AISZX_INTENT_ID") or None,
            "method": req.method,
            "url": req.pretty_url,
            "host": req.pretty_host,
            "req_hash": _sha256(_request_bytes(req)),
            "resp_hash": _sha256(resp.raw_content or b""),
        }
        line = json.dumps(record, sort_keys=True)
        print(line, flush=True)
        outfile = os.environ.get("AISZX_CAPTURE_FILE")
        if outfile:
            with open(outfile, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")


addons = [RecordTraffic()]
