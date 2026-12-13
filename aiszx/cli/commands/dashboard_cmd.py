"""``dashboard`` — serve the read-only engagement dashboard API over HTTP (localhost)."""

from __future__ import annotations

import argparse
from pathlib import Path

from aiszx.app import AppContext
from aiszx.dashboard.server import serve


def register(sub: argparse._SubParsersAction, common: argparse.ArgumentParser) -> None:
    d = sub.add_parser("dashboard", parents=[common],
                       help="serve the read-only engagement dashboard (HTTP, localhost)",
                       description="Starts a small, dependency-free HTTP server exposing the read-only dashboard "
                                   "API over the existing engine (reports, findings, evidence index). Every value "
                                   "served is already secret-redacted; raw evidence files are listed but not opened. "
                                   "Bind to localhost only unless you understand the exposure.")
    d.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    d.add_argument("--port", type=int, default=8787, help="bind port (default: 8787)")
    d.add_argument("--static", metavar="DIR", help="directory of a built frontend to serve at / (optional)")
    d.add_argument("--dev-cors", action="store_true",
                   help="allow cross-origin GETs (for a separate frontend dev server); localhost dev only")
    d.set_defaults(handler=cmd_dashboard)


def cmd_dashboard(ctx: AppContext, args: argparse.Namespace) -> int:
    # Open cross-thread: the server is threaded (so idle browser sockets can't starve requests) and
    # serialises all access with one lock, so sqlite's single-thread guard would only get in the way.
    ctx.open_db(allow_cross_thread=True)  # also fails fast if the data dir is not initialised

    static_dir = None
    if args.static:
        static_dir = Path(args.static).expanduser().resolve()
        if not static_dir.is_dir():
            print(f"error: --static directory not found: {static_dir}")
            return 2

    httpd = serve(ctx, host=args.host, port=args.port, static_dir=static_dir, dev_cors=args.dev_cors)
    where = static_dir if static_dir else "(API only; pass --static to serve a frontend)"
    print(f"Aiszxen dashboard on http://{args.host}:{args.port}  ·  serving {where}")
    print("API root: /api/engagements   ·   Ctrl-C to stop")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping dashboard")
    finally:
        httpd.server_close()
    return 0
