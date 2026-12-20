"""``offensive run|continue|status|approve|deny|stop|list``: goal-driven offensive tasks."""

from __future__ import annotations

import argparse
import sys

from aiszx.app import AppContext
from aiszx.cli.commands import engagement_slug, help_handler
from aiszx.cli.output import confirm, emit_json, table
from aiszx.core.errors import NotFoundError
from aiszx.offensive.runner import OffensiveRunner
from aiszx.offensive.store import OffensiveStore


def register(sub: argparse._SubParsersAction, common: argparse.ArgumentParser) -> None:
    p = sub.add_parser(
        "offensive", parents=[common],
        help="goal-driven offensive tasks (bounded, approval-gated, evidence-first)",
        description="Runs a goal-driven offensive task: the planner proposes bounded intents, every one is "
                    "validated against scope and the risk/approval policy, and intrusive actions always need an "
                    "explicit human decision. Nothing destructive runs automatically.",
    )
    p.set_defaults(handler=help_handler(p))
    osub = p.add_subparsers(dest="offensive_action", metavar="ACTION")

    r = osub.add_parser("run", parents=[common], help="create and run an offensive task against a target")
    r.add_argument("target")
    r.add_argument("--goal", required=True, help="what this task must establish (free text)")
    r.add_argument("--objective", choices=("web", "full", "credentials", "ad", "custom"), default="full",
                   help="narrow the planner's objective (default: full — end-to-end blackbox)")
    r.add_argument("--mode", choices=("assisted", "semi_auto", "auto"), default="assisted",
                   help="approval policy (default: assisted — every action needs your decision)")
    r.set_defaults(handler=cmd_run)

    c = osub.add_parser("continue", parents=[common], help="continue a task (e.g. after approving intents)")
    c.add_argument("task", help="task id or run id")
    c.set_defaults(handler=cmd_continue)

    s = osub.add_parser("status", parents=[common], help="show a task, its intents and assets")
    s.add_argument("task", help="task id or run id")
    s.add_argument("--json", action="store_true")
    s.set_defaults(handler=cmd_status)

    a = osub.add_parser("approve", parents=[common], help="approve a pending intent")
    a.add_argument("task")
    a.add_argument("intent")
    a.add_argument("--note")
    a.set_defaults(handler=lambda ctx, args: _decide(ctx, args, "approved"))

    d = osub.add_parser("deny", parents=[common], help="deny a pending intent")
    d.add_argument("task")
    d.add_argument("intent")
    d.add_argument("--note")
    d.set_defaults(handler=lambda ctx, args: _decide(ctx, args, "denied"))

    st = osub.add_parser("stop", parents=[common], help="request a task stop at the next safe point")
    st.add_argument("task")
    st.add_argument("--reason")
    st.set_defaults(handler=cmd_stop)

    ls = osub.add_parser("list", parents=[common], help="list offensive tasks")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    pr = osub.add_parser("propose", parents=[common], help="manually propose a single intent")
    pr.add_argument("task")
    pr.add_argument("--type", required=True, help="intent type (e.g. custom_command, custom_poc)")
    pr.add_argument("--target", required=True, help="host, host:port or URL (validated against scope)")
    pr.add_argument("--rationale", required=True, help="why this action is proposed")
    pr.add_argument("--argv", nargs="*", default=[], help="argv tokens (custom_command/custom_poc)")
    pr.add_argument("--explanation", default="", help="explanation for custom_command/custom_poc")
    pr.add_argument("--confidence", choices=("low", "medium", "high"), default="low")
    pr.set_defaults(handler=cmd_propose)


def _approver(ctx: AppContext):
    def human(intent) -> bool:
        print(f"\nApproval required: {intent.type} on {intent.target} (risk: {intent.risk})")
        print(f"  rationale: {intent.rationale}")
        if intent.type == "bruteforce":
            print("  ⚠  DISCLAIMER: brute force can lock accounts and generate heavy, detectable traffic.")
            print("     Only proceed if the target has NO lockout policy and you are authorised to test it.")
            if not confirm("Proceed with brute force?", assume_yes=False):
                return False
            return confirm("Confirm a second time?", assume_yes=False)
        return confirm("Approve now?", assume_yes=False)

    human_cb = human if sys.stdin.isatty() else None
    llm_cfg = ctx.config.offensive.llm
    if not (llm_cfg.enabled and llm_cfg.approval_enabled):
        return human_cb

    from aiszx.offensive.llm import LlmApprover
    from aiszx.offensive.models import RISK_ORDER

    llm = LlmApprover(llm_cfg)
    ceiling = llm_cfg.approval_risk_ceiling

    def approve(intent) -> bool:
        if intent.risk in ("intrusive", "destructive") or RISK_ORDER.index(intent.risk) > RISK_ORDER.index(ceiling):
            return human_cb(intent) if human_cb else False
        print(f"\n[llm-approval] {intent.type} on {intent.target} (risk: {intent.risk})")
        decision = llm.approve(intent)
        print(f"  -> {'approved' if decision else 'denied'}")
        return decision

    return approve


def cmd_run(ctx: AppContext, args: argparse.Namespace) -> int:
    runner = OffensiveRunner(ctx, approve=_approver(ctx), progress=print)
    task = runner.create_task(engagement_slug(ctx, args), args.target, goal=args.goal,
                              objective=args.objective, mode=args.mode)
    print(f"Offensive task {task.id} for {task.target_name} "
          f"(objective {task.objective}, mode {task.mode}, phase {task.phase})")
    return _finish(runner.run(task.id), ctx)


def cmd_continue(ctx: AppContext, args: argparse.Namespace) -> int:
    runner = OffensiveRunner(ctx, approve=_approver(ctx), progress=print)
    return _finish(runner.run(args.task), ctx)


def cmd_status(ctx: AppContext, args: argparse.Namespace) -> int:
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    task = _require_task(store, args.task)
    if args.json:
        emit_json(_task_dict(task, store))
    else:
        _print_status(task, store)
    return 0


def cmd_stop(ctx: AppContext, args: argparse.Namespace) -> int:
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    task = _require_task(store, args.task)
    store.request_stop(task.id, args.reason or "stopped by operator")
    print(f"stop requested for task {task.id}")
    return 0


def cmd_list(ctx: AppContext, args: argparse.Namespace) -> int:
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    tasks = store.list_tasks()
    if args.json:
        emit_json([_task_dict(t, store) for t in tasks])
        return 0
    if not tasks:
        print("no offensive tasks yet; create one with `offensive run`")
        return 0
    rows = [(t.id, t.target_name, t.objective, t.mode, t.phase, t.status, t.created_at) for t in tasks]
    print(table(rows, ("TASK", "TARGET", "OBJECTIVE", "MODE", "PHASE", "STATUS", "CREATED")))
    return 0


def cmd_propose(ctx: AppContext, args: argparse.Namespace) -> int:
    from aiszx.offensive.models import PENDING_APPROVAL, IntentCandidate

    payload = {"argv": list(args.argv), "explanation": args.explanation} if args.argv else {}
    candidate = IntentCandidate(type=args.type, target=args.target, payload=payload,
                                rationale=args.rationale, confidence=args.confidence, source="manual")
    runner = OffensiveRunner(ctx, progress=print)
    intent = runner.propose_intent(args.task, candidate)
    print(f"proposed {intent.id} ({intent.type} {intent.target}) — state: {intent.state}")
    if intent.state == PENDING_APPROVAL:
        print(f"approve: python3 pentest.py offensive approve {args.task} {intent.id}")
        print(f"then:    python3 pentest.py offensive continue {args.task}")
    return 0


def _decide(ctx: AppContext, args: argparse.Namespace, decision: str) -> int:
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    task = _require_task(store, args.task)
    intent = store.decide(task.id, args.intent, decision, ctx.actor, note=args.note)
    print(f"{decision} intent {intent.id} ({intent.type} {intent.target})")
    return 0


def _require_task(store: OffensiveStore, ref: str):
    task = store.find_task(ref)
    if task is None:
        raise NotFoundError(f"no offensive task {ref!r}; see `offensive list`")
    return task


def _finish(task, ctx: AppContext) -> int:
    store = OffensiveStore(ctx.db, ctx.config.data_dir)
    _print_status(task, store)
    if task.status == "waiting_approval":
        print(f"Approve pending intents with: python3 pentest.py offensive approve {task.id} INTENT")
        print(f"Then continue with:          python3 pentest.py offensive continue {task.id}")
    return 0 if task.status in ("completed", "waiting_approval", "stopped") else 1


def _print_status(task, store: OffensiveStore) -> None:
    stats = store.refresh_stats(task.id)
    total = sum(stats["intents"].values())
    print(f"task {task.id}: {task.status} (phase {task.phase})")
    print(f"  target    : {task.target_name}")
    print(f"  goal      : {task.goal}")
    print(f"  objective : {task.objective}   mode: {task.mode}")
    print(f"  intents   : {total} total, {stats['assets']} assets, "
          f"{stats['pending_approvals']} awaiting approval, {stats['findings']} finding(s)")
    intents = store.intents(task.id)
    if intents:
        rows = [(i.id, i.type, i.target, i.state, i.risk) for i in intents]
        print(table(rows, ("INTENT", "TYPE", "TARGET", "STATE", "RISK"), indent="  "))
    vulns = [a for a in store.assets(task.id) if a.kind == "vulnerability"]
    if vulns:
        rows = [(a.value.get("template") or "", a.value.get("severity") or "",
                 a.value.get("cve") or "", a.value.get("url") or "") for a in vulns]
        print(table(rows, ("VULN (template)", "SEVERITY", "CVE", "URL"), indent="  "))


def _task_dict(task, store: OffensiveStore) -> dict:
    intents = store.intents(task.id)
    return {
        "id": task.id, "target": task.target_name, "goal": task.goal, "objective": task.objective,
        "mode": task.mode, "phase": task.phase, "status": task.status, "run_id": task.run_id,
        "pinned_address": task.pinned_address, "stats": task.stats,
        "intents": [{
            "id": i.id, "type": i.type, "target": i.target, "risk": i.risk, "phase": i.phase,
            "state": i.state, "confidence": i.confidence, "rationale": i.rationale,
        } for i in intents],
        "vulnerabilities": [
            {"template": a.value.get("template"), "severity": a.value.get("severity"),
             "cve": a.value.get("cve"), "url": a.value.get("url"), "name": a.value.get("name")}
            for a in store.assets(task.id) if a.kind == "vulnerability"
        ],
    }

