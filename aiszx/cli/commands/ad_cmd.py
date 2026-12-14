"""``ad status|domains|users|groups|computers|coverage|identities``: Active Directory assessment.

Reads and writes the domain-level AD data model (migration 0014) for an engagement. Read-only
inventory adapters (LDAP inventory, headless BloodHound.py collection, `certipy find`, `bloodyAD`)
populate it from a live directory; this command manages what those adapters record.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from aiszx.ad import identity, inventory, paths, planner_feed
from aiszx.ad.store import AdStore
from aiszx.app import AppContext
from aiszx.cli.commands import engagement_slug, help_handler
from aiszx.cli.output import emit_json, table


def register(sub: argparse._SubParsersAction, common: argparse.ArgumentParser) -> None:
    p = sub.add_parser("ad", parents=[common],
                       help="Active Directory assessment (foundation: domain model, identities, coverage)")
    p.set_defaults(handler=help_handler(p))
    asub = p.add_subparsers(dest="ad_action", metavar="ACTION")

    s = asub.add_parser("status", parents=[common], help="AD summary for the engagement")
    s.add_argument("--json", action="store_true")
    s.set_defaults(handler=cmd_status)

    d = asub.add_parser("domains", parents=[common], help="list discovered AD domains")
    d.add_argument("--json", action="store_true")
    d.set_defaults(handler=cmd_domains)

    for label, kind in (("users", "user"), ("groups", "group"), ("computers", "computer")):
        k = asub.add_parser(label, parents=[common], help=f"list directory {label}")
        k.add_argument("--json", action="store_true")
        k.set_defaults(handler=cmd_objects, _kind=kind)

    c = asub.add_parser("coverage", parents=[common], help="show the AD coverage ledger")
    c.add_argument("--json", action="store_true")
    c.set_defaults(handler=cmd_coverage)

    inv = asub.add_parser("inventory", parents=[common],
                          help="enumerate a domain controller read-only (LDAP) into the domain model")
    inv.add_argument("target", help="domain controller address (IP or hostname)")
    inv.add_argument("--port", type=int, default=389)
    inv.add_argument("--username", help="LDAP bind username (optional; anonymous by default)")
    inv.add_argument("--password", help="LDAP bind password (optional)")
    inv.add_argument("--domain", help="AD domain (required for --bloodhound/--certipy)")
    inv.add_argument("--bloodhound", action="store_true", help="run headless BloodHound.py collection")
    inv.add_argument("--certipy", action="store_true", help="run `certipy find` ADCS assessment")
    inv.add_argument("--bloodyad", action="store_true", help="run `bloodyAD get trusts` read-only inspection")
    inv.set_defaults(handler=cmd_inventory)

    rpt = asub.add_parser("report", parents=[common], help="render a domain-level AD report (Markdown)")
    rpt.add_argument("--json", action="store_true")
    rpt.set_defaults(handler=cmd_report)

    ident = asub.add_parser("identities", parents=[common], help="identity candidates (OSINT/usernames)")
    isub = ident.add_subparsers(dest="identity_action", metavar="ACTION")
    imp = isub.add_parser("import", parents=[common], help="import names from CSV and generate usernames")
    imp.add_argument("csv", help="CSV file with a `name` (or `first`/`last`) column and optional `email`")
    imp.set_defaults(handler=cmd_import)
    ls = isub.add_parser("list", parents=[common], help="list identity candidates")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_identities_list)
    ident.set_defaults(handler=help_handler(ident))

    own = asub.add_parser("owned", parents=[common], help="mark principals as owned (attack-path seeds)")
    osub = own.add_subparsers(dest="owned_action", metavar="ACTION")
    oa = osub.add_parser("add", parents=[common], help="mark principal(s) as owned")
    oa.add_argument("name", nargs="+", help="principal name(s) to mark as owned")
    oa.set_defaults(handler=cmd_owned_add)
    ol = osub.add_parser("list", parents=[common], help="list owned principals")
    ol.add_argument("--json", action="store_true")
    ol.set_defaults(handler=cmd_owned_list)
    osy = osub.add_parser("sync", parents=[common],
                          help="import owned principals from confirmed offensive credentials/hashes")
    osy.set_defaults(handler=cmd_owned_sync)
    own.set_defaults(handler=help_handler(own))

    pth = asub.add_parser("paths", parents=[common], help="show attack paths from owned to high-value principals")
    pth.add_argument("--json", action="store_true")
    pth.set_defaults(handler=cmd_paths)

    fu = asub.add_parser("followups", parents=[common], help="map observed AD edges to gated follow-up intents")
    fu.add_argument("--json", action="store_true")
    fu.set_defaults(handler=cmd_followups)


def _store(ctx: AppContext) -> AdStore:
    return AdStore(ctx.db)


def _eng(ctx: AppContext, args: argparse.Namespace):
    slug = engagement_slug(ctx, args)
    return ctx.engagements().get(slug), slug


def cmd_status(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    st = _store(ctx).status(eng.id)
    if args.json:
        emit_json({"engagement": slug, **st})
        return 0
    k = st["objects_by_kind"]
    print(f"AD assessment — {slug}")
    print(f"  domains    : {st['domains']}")
    print(f"  users      : {k['user']}")
    print(f"  groups     : {k['group']}")
    print(f"  computers  : {k['computer']}")
    print(f"  identities : {st['identities']}")
    print(f"  coverage   : {st['coverage_checks']} check(s)")
    return 0


def cmd_domains(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    domains = _store(ctx).domains(eng.id)
    if args.json:
        emit_json(domains)
        return 0
    if not domains:
        print(f"No AD domains recorded for {slug}.")
        return 0
    print(table([(d["dns_domain"], d["netbios_name"] or "-", d["domain_sid"] or "-", d["source"])
                 for d in domains], ("DOMAIN", "NETBIOS", "SID", "SOURCE")))
    return 0


def cmd_objects(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    kind = args._kind
    rows = []
    for d in store.domains(eng.id):
        for o in store.objects(d["id"], kind=kind):
            rows.append({"domain": d["dns_domain"], "name": o["name"],
                         "sam": o["sam_account"] or "", "upn": o["upn"] or ""})
    if args.json:
        emit_json(rows)
        return 0
    if not rows:
        print(f"No {kind}s recorded for {slug}.")
        return 0
    print(table([(r["domain"], r["name"], r["sam"], r["upn"]) for r in rows],
                ("DOMAIN", "NAME", "SAM", "UPN")))
    return 0


def cmd_coverage(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    rows = []
    for d in store.domains(eng.id):
        for c in store.coverage(d["id"]):
            rows.append({"domain": d["dns_domain"], "check": c["check_key"], "outcome": c["outcome"],
                         "note": c["note"] or "", "finished_at": c["finished_at"]})
    if args.json:
        emit_json(rows)
        return 0
    if not rows:
        print(f"No AD coverage recorded for {slug}.")
        return 0
    print(table([(r["domain"], r["check"], r["outcome"], r["note"]) for r in rows],
                ("DOMAIN", "CHECK", "OUTCOME", "NOTE")))
    return 0


def cmd_inventory(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    runner = ctx.runner()
    summary = inventory.run_ldap_inventory(store, eng.id, args.target, port=args.port,
                                           runner=runner, username=args.username,
                                           password=args.password)
    if not summary.get("ok"):
        print(f"error: {summary.get('error')}", file=sys.stderr)
        return 1
    counts = summary["objects"]
    print(f"AD inventory for {args.target} → domain {summary['domain']} ({slug})")
    print(f"  users      : {counts['user']}")
    print(f"  groups     : {counts['group']}")
    print(f"  computers  : {counts['computer']}")
    print(f"  coverage   : {', '.join(sorted(summary['coverage']))}")
    if args.bloodhound or args.certipy or args.bloodyad:
        if not (args.domain and args.username and args.password):
            print("error: --bloodhound/--certipy/--bloodyad require --domain, --username and --password",
                  file=sys.stderr)
            return 2
        if args.bloodhound:
            bh = inventory.run_bloodhound_inventory(store, eng.id, args.target, domain=args.domain,
                                                    username=args.username, password=args.password,
                                                    runner=runner)
            if bh.get("ok"):
                print(f"  bloodhound : {bh.get('relationships', 0)} relationship(s)")
            else:
                print(f"  bloodhound : failed: {bh.get('error')}")
        if args.certipy:
            cp = inventory.run_certipy_assessment(store, eng.id, args.target, domain=args.domain,
                                                  username=args.username, password=args.password,
                                                  runner=runner)
            if cp.get("ok"):
                print(f"  certipy    : {cp.get('adcs_findings', 0)} ADCS finding(s)")
            else:
                print(f"  certipy    : failed: {cp.get('error')}")
        if args.bloodyad:
            bd = inventory.run_bloodyad_inspection(store, eng.id, args.target, domain=args.domain,
                                                   username=args.username, password=args.password,
                                                   runner=runner)
            if bd.get("ok"):
                print(f"  bloodyad   : {bd.get('check')} recorded")
            else:
                print(f"  bloodyad   : failed: {bd.get('error')}")
    return 0


def cmd_report(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    if args.json:
        emit_json({"engagement": slug, "domains": store.domains(eng.id),
                   "identities": store.identity_candidates(eng.id),
                   "coverage": [c for d in store.domains(eng.id) for c in store.coverage(d["id"])]})
        return 0
    print(inventory.render_report(store, eng.id))
    return 0


def cmd_identities_list(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    rows = _store(ctx).identity_candidates(eng.id)
    if args.json:
        emit_json(rows)
        return 0
    if not rows:
        print(f"No identity candidates for {slug}. Import names with `ad identities import <csv>`.")
        return 0
    print(table([(r["name"], r["username"], r["upn"] or "", r["source"]) for r in rows],
                ("NAME", "USERNAME", "UPN", "SOURCE")))
    return 0


def cmd_import(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    path = Path(args.csv)
    if not path.is_file():
        print(f"error: CSV not found: {path}", file=sys.stderr)
        return 2
    rows = identity.import_csv(path.read_text(encoding="utf-8", errors="replace"))
    added = _store(ctx).import_identities(eng.id, rows, source="csv")
    print(f"Imported {len(rows)} name(s) -> {added} username candidate(s) into {slug}.")
    return 0


def cmd_owned_add(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    added = 0
    for d in store.domains(eng.id):
        for name in args.name:
            if store.add_owned(d["id"], name, source="manual"):
                added += 1
    print(f"Marked {added} principal(s) as owned in {slug}.")
    return 0


def cmd_owned_list(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    rows = []
    for d in store.domains(eng.id):
        for o in store.owned(d["id"]):
            rows.append({"domain": d["dns_domain"], "name": o["name"], "source": o["source"]})
    if args.json:
        emit_json(rows)
        return 0
    if not rows:
        print(f"No owned principals for {slug}. Use `ad owned add <name>` or `ad owned sync`.")
        return 0
    print(table([(r["domain"], r["name"], r["source"]) for r in rows], ("DOMAIN", "NAME", "SOURCE")))
    return 0


def cmd_owned_sync(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    names = planner_feed.owned_from_offensive(ctx.db, eng.id)
    added = 0
    for d in store.domains(eng.id):
        for name in sorted(names):
            if store.add_owned(d["id"], name, source="offensive"):
                added += 1
    print(f"Synced {len(names)} confirmed principal(s) ({added} newly owned) into {slug}.")
    return 0


def cmd_paths(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    result = []
    for d in store.domains(eng.id):
        rels = store.relationships(d["id"])
        owned = [o["name"] for o in store.owned(d["id"])]
        targets = paths.high_value_nodes(rels, store.objects(d["id"]))
        found = paths.find_paths(rels, owned, targets) if owned else []
        result.append({"domain": d["dns_domain"], "owned": owned,
                       "targets": sorted(targets), "paths": found})
    if args.json:
        emit_json(result)
        return 0
    if not result:
        print(f"No AD domains recorded for {slug}. Run `ad inventory <dc>`.")
        return 0
    for r in result:
        print(f"Attack paths — {r['domain']}")
        if not r["owned"]:
            print("  (no owned principals; run `ad owned add <name>` or `ad owned sync`)")
        elif not r["paths"]:
            print("  no path from an owned principal to a high-value target")
        else:
            for p in r["paths"]:
                print(f"  {p['target']} in {p['length']} hop(s): {' -> '.join(p['path'])}")
    return 0


def cmd_followups(ctx: AppContext, args: argparse.Namespace) -> int:
    eng, slug = _eng(ctx, args)
    store = _store(ctx)
    items = planner_feed.followup_candidates(store, eng.id)
    if args.json:
        emit_json(items)
        return 0
    if not items:
        print(f"No AD edges map to a follow-up intent for {slug}.")
        return 0
    print(table([(i["relation"], i["intent"] or "-", i["gate"] or "-", i.get("note") or "")
                 for i in items], ("RELATION", "FOLLOW-UP", "GATE", "NOTE")))
    return 0

