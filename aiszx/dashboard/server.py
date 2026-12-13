"""Dependency-free HTTP server for the dashboard API (read views, live runs, and management writes).

Stdlib ``http.server`` only — no FastAPI/uvicorn — to keep the project's runtime dependencies to
PyYAML + Jinja2. Requests are handled one at a time (the sqlite connection has thread affinity and
every response is small and fast), which is ample for a single-operator localhost tool.

Routes (see ``dashboard/contract/API-CONTRACT.md``):
    GET /api/engagements
    GET /api/engagements/{slug}
    GET /api/engagements/{slug}/targets/{target}/report
    GET /api/engagements/{slug}/targets/{target}/findings[?severity=&confidence=&classification=]
    GET /api/engagements/{slug}/targets/{target}/evidence
    GET /api/engagements/{slug}/targets/{target}/history            past runs (list)
    GET /api/engagements/{slug}/targets/{target}/history/{run_id}   one run in detail (redacted)
    GET /api/engagements/{slug}/targets/{target}/compare[?from=&to=] run-to-run diff (redacted)
    GET /api/engagements/{slug}/targets/{target}/report/location      where report files live (no export)
    GET  /api/tasks[?engagement=&target=]         live: offensive tasks
    GET  /api/tasks/{id}                          live: task state
    GET  /api/tasks/{id}/events[?after=&limit=]   live: event log (cursor-polled)
    GET  /api/tasks/{id}/console[?after=&limit=]  live: terminal-style output lines (cursor-polled)
    GET  /api/tasks/{id}/graph                     live: exploration graph
    GET  /api/tasks/{id}/approvals                 live: pending approvals (grouped)
    GET  /api/tasks/{id}/decisions                 live: recorded decisions (crash recovery)
    POST /api/tasks                                 live: create + start a run
    POST /api/tasks/{id}/resume                     live: resume a parked run
    POST /api/tasks/{id}/decide                     live: approve/deny pending intents
    POST /api/tasks/{id}/stop                       live: stop (cooperative, or finalise if parked)
    POST /api/engagements                            manage: create an engagement
    POST /api/engagements/{slug}                     manage: update engagement metadata (incl. auth ref)
    POST /api/engagements/{slug}/targets             manage: add a target
    POST /api/engagements/{slug}/targets/archive     manage: archive a target
    POST /api/engagements/{slug}/targets/repin       manage: re-pin a target to an address
    POST /api/engagements/{slug}/scope               manage: add an include/exclude scope rule
    POST /api/engagements/{slug}/scope/remove        manage: remove a scope rule
    POST /api/engagements/{slug}/scope/check         manage: check a value against scope (read-only)
    POST /api/findings/{finding_id}/mark             manage: record an analyst classification
    GET /  (+ static assets)  -> the built frontend in <dir>, if present; else a JSON hint.

These run intrusive actions through the engine's own approval gate. Live updates use short-polling,
not SSE.
"""

from __future__ import annotations

import ipaddress
import json
import re
import urllib.parse
from http import HTTPStatus
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from aiszx.app import AppContext
from aiszx.dashboard.live import LiveConflict, LiveNotFound, LiveService
from aiszx.dashboard.manage import ManageService
from aiszx.dashboard.service import Conflict, DashboardService, NotFound

_ENG = r"(?P<slug>[^/]+)"
_TGT = r"(?P<target>[^/]+)"
_TASK = r"(?P<task>[^/]+)"


def _q1(q: dict[str, list[str]], key: str) -> str | None:
    v = q.get(key)
    return v[0] if v else None


def _live_routes(live: LiveService) -> list[tuple[re.Pattern, Callable[..., dict[str, Any]]]]:
    return [
        (re.compile(rf"^/api/tasks/{_TASK}/events$"),
         lambda m, q: live.events(_dec(m["task"]), int(_q1(q, "after") or 0), int(_q1(q, "limit") or 200))),
        (re.compile(rf"^/api/tasks/{_TASK}/console$"),
         lambda m, q: live.console(_dec(m["task"]), int(_q1(q, "after") or 0), int(_q1(q, "limit") or 200))),
        (re.compile(rf"^/api/tasks/{_TASK}/graph$"),
         lambda m, q: live.graph(_dec(m["task"]))),
        (re.compile(rf"^/api/tasks/{_TASK}/approvals$"),
         lambda m, q: live.approvals(_dec(m["task"]))),
        (re.compile(rf"^/api/tasks/{_TASK}/decisions$"),
         lambda m, q: live.decisions(_dec(m["task"]))),
        (re.compile(r"^/api/policy$"),
         lambda m, q: live.policy()),
        (re.compile(rf"^/api/tasks/{_TASK}$"),
         lambda m, q: live.state(_dec(m["task"]))),
        (re.compile(r"^/api/tasks$"),
         lambda m, q: live.tasks(_q1(q, "engagement"), _q1(q, "target"))),
    ]


def _routes(svc: DashboardService) -> list[tuple[re.Pattern, Callable[..., dict[str, Any]]]]:
    return [
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/report$"),
         lambda m, q: svc.target_report(_dec(m["slug"]), _dec(m["target"]))),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/findings$"),
         lambda m, q: svc.target_findings(_dec(m["slug"]), _dec(m["target"]), q)),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/evidence$"),
         lambda m, q: svc.target_evidence(_dec(m["slug"]), _dec(m["target"]))),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/history/(?P<run>[^/]+)$"),
         lambda m, q: svc.target_run(_dec(m["slug"]), _dec(m["target"]), _dec(m["run"]))),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/history$"),
         lambda m, q: svc.target_history(_dec(m["slug"]), _dec(m["target"]))),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/compare$"),
         lambda m, q: svc.target_compare(_dec(m["slug"]), _dec(m["target"]),
                                         _q1(q, "from"), _q1(q, "to"))),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/{_TGT}/report/location$"),
         lambda m, q: svc.report_location(_dec(m["slug"]), _dec(m["target"]))),
        (re.compile(rf"^/api/engagements/{_ENG}$"),
         lambda m, q: svc.engagement_detail(_dec(m["slug"]))),
        (re.compile(r"^/api/engagements$"),
         lambda m, q: svc.overview()),
    ]


def _dec(s: str) -> str:
    return urllib.parse.unquote(s)


def _is_ip_or_localhost(hostname: str) -> bool:
    """True for an IP literal or 'localhost'. A DNS-rebinding attack needs a DOMAIN that resolves to
    loopback, so rejecting any domain name (while allowing IP literals) defeats it without blocking
    legitimate direct access by IP (loopback or LAN)."""
    if hostname == "localhost":
        return True
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        return False


def _origin_is_self(origin: str, port: int) -> bool:
    """True when an Origin header names this same server (IP/localhost host on our bound port). Used to
    refuse cross-site (CSRF) writes in production; a page on a domain, or a different port, fails."""
    try:
        u = urllib.parse.urlparse(origin)
    except ValueError:
        return False
    if u.scheme not in ("http", "https"):
        return False
    if not _is_ip_or_localhost(u.hostname or ""):
        return False
    oport = u.port if u.port is not None else (443 if u.scheme == "https" else 80)
    return oport == port


def _manage_routes(manage: ManageService) -> list[tuple[re.Pattern, Callable[..., dict[str, Any]]]]:
    """Write routes — CLI/GUI parity. Each delegates to the same store the matching CLI command uses.

    All anchored with ``$``, so the more specific target/scope sub-paths never shadow the collection
    routes; order among them is therefore irrelevant.
    """
    return [
        (re.compile(rf"^/api/engagements/{_ENG}/targets/archive$"),
         lambda m, body: manage.archive_target(_dec(m["slug"]), body)),
        (re.compile(rf"^/api/engagements/{_ENG}/targets/repin$"),
         lambda m, body: manage.repin_target(_dec(m["slug"]), body)),
        (re.compile(rf"^/api/engagements/{_ENG}/targets$"),
         lambda m, body: manage.add_target(_dec(m["slug"]), body)),
        (re.compile(rf"^/api/engagements/{_ENG}/scope/remove$"),
         lambda m, body: manage.remove_scope(_dec(m["slug"]), body)),
        (re.compile(rf"^/api/engagements/{_ENG}/scope/check$"),
         lambda m, body: manage.check_scope(_dec(m["slug"]), str(body.get("value") or ""),
                                            resolve=bool(body.get("resolve")))),
        (re.compile(rf"^/api/engagements/{_ENG}/scope$"),
         lambda m, body: manage.add_scope(_dec(m["slug"]), body)),
        (re.compile(rf"^/api/engagements/{_ENG}$"),
         lambda m, body: manage.update_engagement(_dec(m["slug"]), body)),
        (re.compile(r"^/api/engagements$"),
         lambda m, body: manage.create_engagement(body)),
    ]


def make_handler(svc: DashboardService, live: LiveService, manage: ManageService,
                 static_dir: Path | None,
                 *, actor: str = "operator") -> type[BaseHTTPRequestHandler]:
    routes = _routes(svc) + _live_routes(live)
    post_routes = [
        (re.compile(rf"^/api/tasks/{_TASK}/stop$"),
         lambda m, body: live.stop(_dec(m["task"]), str(body.get("reason") or ""), actor)),
        (re.compile(rf"^/api/tasks/{_TASK}/resume$"),
         lambda m, body: live.resume(_dec(m["task"]))),
        (re.compile(rf"^/api/tasks/{_TASK}/decide$"),
         lambda m, body: live.decide(_dec(m["task"]), list(body.get("intent_ids") or []),
                                     str(body.get("decision") or ""), actor, body.get("note"))),
        (re.compile(r"^/api/tasks$"),
         lambda m, body: live.start(str(body.get("engagement") or ""), str(body.get("target") or ""),
                                    goal=str(body.get("goal") or ""),
                                    objective=str(body.get("objective") or "web"),
                                    mode=str(body.get("mode") or "assisted"))),
        (re.compile(r"^/api/findings/(?P<finding>[^/]+)/mark$"),
         lambda m, body: manage.mark_finding(_dec(m["finding"]), body)),
    ] + _manage_routes(manage)

    class Handler(BaseHTTPRequestHandler):
        server_version = "AiszxenDashboard/1"
        protocol_version = "HTTP/1.1"

        # -- plumbing -------------------------------------------------------
        # No CORS headers are ever sent: the dashboard is same-origin (the built app is served from this
        # same server, and the dev setup proxies through Vite so requests arrive same-origin). Without a
        # cross-origin allowance, no other site can read a response. There is deliberately no permissive
        # dev-CORS mode: it would let any page both drive and read the local API (the S3 hole).
        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def log_message(self, fmt: str, *args: Any) -> None:  # keep the console quiet
            pass

        def _guard_request(self) -> bool:
            """Refuse DNS-rebinding and cross-site requests before any routing. Applies to reads and
            writes. On refusal it answers and closes the connection (the body is left undrained, so the
            socket must not be reused). Returns True when the request may proceed."""
            host = (self.headers.get("Host") or "")
            hostname = host.rsplit(":", 1)[0].strip().strip("[]") if host else ""
            if not _is_ip_or_localhost(hostname):
                self.close_connection = True
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden", "detail": "Host not allowed"})
                return False
            # Cross-origin (CSRF) is always refused: a present Origin must name this same server.
            origin = (self.headers.get("Origin") or "").strip()
            if origin and not _origin_is_self(origin, self.server.server_address[1]):
                self.close_connection = True
                self._send_json(HTTPStatus.FORBIDDEN,
                                {"error": "forbidden", "detail": "cross-origin request refused"})
                return False
            if self.command == "POST":
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if length > 0 and ctype != "application/json":
                    self.close_connection = True
                    self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                                    {"error": "unsupported_media_type", "detail": "body must be application/json"})
                    return False
            return True

        def do_OPTIONS(self) -> None:  # noqa: N802
            # No CORS headers: a cross-origin preflight gets no allowance, so the browser blocks the call.
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()

        def do_HEAD(self) -> None:  # noqa: N802
            self.do_GET()

        # -- routing --------------------------------------------------------
        def do_GET(self) -> None:  # noqa: N802
            if not self._guard_request():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/"):
                self._handle_api(path, urllib.parse.parse_qs(parsed.query))
            else:
                self._handle_static(path)

        def do_POST(self) -> None:  # noqa: N802
            if not self._guard_request():
                return
            path = urllib.parse.urlparse(self.path).path
            body = self._read_json_body()
            for pattern, handler in post_routes:
                m = pattern.match(path)
                if m:
                    self._guarded(handler, m.groupdict(), body)
                    return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def _read_json_body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0:
                    return {}
                raw = self.rfile.read(length).decode("utf-8")
                data = json.loads(raw)
                return data if isinstance(data, dict) else {}
            except (ValueError, OSError):
                return {}

        def _handle_api(self, path: str, query: dict[str, list[str]]) -> None:
            for pattern, handler in routes:
                m = pattern.match(path)
                if m:
                    self._guarded(handler, m.groupdict(), query)
                    return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def _guarded(self, call: Callable[..., dict[str, Any]], *args: Any) -> None:
            try:
                self._send_json(HTTPStatus.OK, call(*args))
            except (NotFound, LiveNotFound):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
            except (LiveConflict, Conflict) as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": "conflict", "detail": str(exc)})
            except Exception as exc:  # never leak a stack trace to the browser
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                                {"error": "internal_error", "detail": str(exc)})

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
          static_dir: Path | None = None) -> ThreadingHTTPServer:
    """Build and return a running-capable server. Caller invokes serve_forever().

    Threaded so a browser's idle keep-alive/preconnect sockets cannot starve real requests (a plain
    single-threaded HTTPServer hangs under Chrome). Both services share ONE SQLite connection and ONE
    lock, so handler threads serialise every DB access rather than touching the connection concurrently.
    """
    db_lock = threading.Lock()
    svc = DashboardService(app, lock=db_lock)
    live = LiveService(app, lock=db_lock)
    manage = ManageService(app, lock=db_lock)
    handler = make_handler(svc, live, manage, static_dir, actor=app.actor)
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True  # don't let lingering handler threads block interpreter shutdown
    return httpd
