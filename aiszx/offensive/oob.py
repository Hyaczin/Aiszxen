"""Out-of-band (OOB) HTTP listener for SSRF detection.

SSRF is confirmed by making the target fetch a callback URL that points back to this listener. The
listener is a tiny stdlib HTTP server on an ephemeral port, recording every request's path (token),
so an adapter can inject ``http://<lhost>:<port>/<token>`` and later ask ``hit(token)``.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class OobServer:
    def __init__(self) -> None:
        self.hits: dict[str, list[str]] = {}
        self._httpd: HTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self, host: str = "0.0.0.0", port: int = 0) -> int:
        if self._httpd is not None:
            return self._httpd.server_port
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _record(self) -> None:
                token = self.path.lstrip("/").split("?")[0]
                outer.hits.setdefault(token, []).append(
                    f"{self.client_address[0]} {self.command} {self.path}")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok")

            do_GET = _record
            do_POST = _record

            def log_message(self, *args) -> None:  # silence request logging
                pass

        self._httpd = HTTPServer((host, port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self._httpd.server_port

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def hit(self, token: str) -> bool:
        return token in self.hits


_server: OobServer | None = None


def get_oob_server() -> OobServer:
    global _server
    if _server is None:
        _server = OobServer()
    return _server
