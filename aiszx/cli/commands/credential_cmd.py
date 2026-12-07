"""``credential add|list|remove``: operator-supplied credentials for authenticated scanning."""

from __future__ import annotations

import argparse
import getpass
import sys

from aiszx.app import AppContext
from aiszx.cli.commands import engagement_slug, help_handler
from aiszx.cli.output import emit_json, table
from aiszx.offensive.store import OffensiveStore

_PROTOCOLS = ("smb", "ssh", "ftp", "mysql", "ldap", "winrm", "mssql", "http")


def register(sub: argparse._SubParsersAction, common: argparse.ArgumentParser) -> None:
    p = sub.add_parser("credential", help="supply credentials for authenticated scanning")
    p.set_defaults(handler=help_handler(p))
    csub = p.add_subparsers(dest="credential_action", metavar="ACTION")

    a = csub.add_parser("add", parents=[common], help="store a credential for a target")
    a.add_argument("target")
    a.add_argument("username")
    a.add_argument("--protocol", required=True, choices=_PROTOCOLS)
    a.add_argument("--password", help="password (omit to be prompted interactively)")
    a.set_defaults(handler=cmd_add)

    ls = csub.add_parser("list", parents=[common], help="list stored credentials for a target (never shows passwords)")
    ls.add_argument("target")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    rm = csub.add_parser("remove", parents=[common], help="remove a stored credential")
    rm.add_argument("target")
    rm.add_argument("username")
    rm.add_argument("--protocol", required=True, choices=_PROTOCOLS)
    rm.set_defaults(handler=cmd_remove)


def cmd_add(ctx: AppContext, args: argparse.Namespace) -> int:
    eng = ctx.engagements().get(engagement_slug(ctx, args))
    target = ctx.targets().get(eng, args.target)
    password = args.password
    if password is None:
        if not sys.stdin.isatty():
            print("error: --password is required when stdin is not a terminal", file=sys.stderr)
            return 2
        password = getpass.getpass(f"Password for {args.username}@{args.protocol}: ")
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    created = store.add_credential(target.id, args.protocol, args.username, password)
    print(f"{'Added' if created else 'Updated'} {args.protocol} credential for {args.username} on {target.canonical}")
    return 0


def cmd_list(ctx: AppContext, args: argparse.Namespace) -> int:
    eng = ctx.engagements().get(engagement_slug(ctx, args))
    target = ctx.targets().get(eng, args.target)
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    creds = store.list_credentials(target.id)
    if args.json:
        emit_json([{"protocol": c["protocol"], "username": c["username"], "created_at": c["created_at"]} for c in creds])
        return 0
    if not creds:
        print(f"No stored credentials for {target.canonical}.")
        return 0
    print(f"Credentials for {target.canonical} (passwords never shown):")
    print(table([(c["protocol"], c["username"], c["created_at"]) for c in creds],
                ("PROTOCOL", "USERNAME", "ADDED")))
    return 0


def cmd_remove(ctx: AppContext, args: argparse.Namespace) -> int:
    eng = ctx.engagements().get(engagement_slug(ctx, args))
    target = ctx.targets().get(eng, args.target)
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    removed = store.remove_credential(target.id, args.protocol, args.username)
    print(f"{'Removed' if removed else 'Not found (no change)'} {args.protocol} credential for {args.username} on {target.canonical}")
    return 0 if removed else 1
