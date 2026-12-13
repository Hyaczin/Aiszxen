"""Dependency-free HTTP server for the read-only dashboard API.

Stdlib ``http.server`` only — no FastAPI/uvicorn — to keep the project's runtime dependencies to
PyYAML + Jinja2. Requests are handled one at a time (the sqlite connection has thread affinity and
every response is small and fast), which is ample for a single-operator localhost tool.

Routes (see ``dashboard/contract/API-CONTRACT.md``):
    GET /api/engagements
    GET /api/engagements/{slug}
    GET /api/engagements/{slug}/targets/{target}/report
    GET /api/engagements/{slug}/targets/{target}/findings[?severity=&confidence=&classification=]
    GET /api/engagements/{slug}/targets/{target}/evidence
    GET /  (+ static assets)  -> the built frontend in <dir>, if present; else a JSON hint.

The live/approval/Stop phase (runs, SSE, approvals) is intentionally absent.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Callable

from aiszx.app import AppContext
from aiszx.dashboard.service import DashboardService, NotFound

_ENG = r"(?P<slug>[^/]+)"
_TGT = r"(?P<target>[^/]+)"


def _routes(svc: DashboardService) -> list[tuple[re.Pattern, Callable[..., dict[str, Any]]]]:
    return [
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/report$"),
         lambda m, q: svc.target_report(_dec(m["slug"]), _dec(m["target"]))),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/findings$"),
         lambda m, q: svc.target_findings(_dec(m["slug"]), _dec(m["target"]), q)),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/evidence$"),
         lambda m, q: svc.target_evidence(_dec(m["slug"]), _dec(m["target"]))),
        (re.compile(rf"^/api/engagements/{_ENG}$"),
         lambda m, q: svc.engagement_detail(_dec(m["slug"]))),
        (re.compile(r"^/api/engagements$"),
         lambda m, q: svc.overview()),
    ]


def _dec(s: str) -> str:
    return urllib.parse.unquote(s)


def make_handler(svc: DashboardService, static_dir: Path | None, *, dev_cors: bool) -> type[BaseHTTPRequestHandler]:
    routes = _routes(svc)

    class Handler(BaseHTTPRequestHandler):
        server_version = "AiszxenDashboard/1"
        protocol_version = "HTTP/1.1"

        # -- plumbing -------------------------------------------------------
        def _cors(self) -> None:
            if dev_cors:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._cors()
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._cors()
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def log_message(self, fmt: str, *args: Any) -> None:  # keep the console quiet
            pass

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self._cors()
            self.end_headers()

        def do_HEAD(self) -> None:  # noqa: N802
            self.do_GET()

        # -- routing --------------------------------------------------------
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/"):
                self._handle_api(path, urllib.parse.parse_qs(parsed.query))
            else:
                self._handle_static(path)

        def _handle_api(self, path: str, query: dict[str, list[str]]) -> None:
            for pattern, handler in routes:
                m = pattern.match(path)
                if m:
                    try:
                        self._send_json(HTTPStatus.OK, handler(m.groupdict(), query))
                    except NotFound:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                    except Exception as exc:  # never leak a stack trace to the browser
                        self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                                        {"error": "internal_error", "detail": str(exc)})
                    return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def _handle_static(self, path: str) -> None:
            if static_dir is None:
                self._send_json(HTTPStatus.OK, {
                    "service": "aiszxen-dashboard",
                    "note": "API is up. No frontend build is bundled; see dashboard/contract/API-CONTRACT.md.",
                    "endpoints": ["/api/engagements"]})
                return
            rel = path.lstrip("/") or "index.html"
            candidate = (static_dir / rel).resolve()
            try:
                candidate.relative_to(static_dir.resolve())  # block path traversal
            except ValueError:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
                return
            if not candidate.is_file():
                candidate = static_dir / "index.html"  # SPA fallback
            if not candidate.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return
            self._send_bytes(HTTPStatus.OK, candidate.read_bytes(), _content_type(candidate))

    return Handler


_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".ico": "image/x-icon", ".woff": "font/woff", ".woff2": "font/woff2",
    ".map": "application/json",
}


def _content_type(path: Path) -> str:
    return _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def serve(app: AppContext, *, host: str = "127.0.0.1", port: int = 8787,
          static_dir: Path | None = None, dev_cors: bool = False) -> HTTPServer:
    """Build and return a running-capable HTTPServer. Caller invokes serve_forever()."""
    svc = DashboardService(app)
    handler = make_handler(svc, static_dir, dev_cors=dev_cors)
    return HTTPServer((host, port), handler)
