// Development and tests only. A small stand-in for the live endpoints that changes when it is asked to decide or stop,
// which the fixed answers in contract/sample/live.sample.json cannot do. Shapes and literals follow the contract.
// Everything in it is invented, and nothing is run.
type Json = Record<string, any>;
export type Reply = { status: number; body: unknown };
const ok = (body: unknown): Reply => ({ status: 200, body });
const conflict = (detail: string): Reply => ({ status: 409, body: { error: "conflict", detail } });
const missing: Reply = { status: 404, body: { error: "not_found" } };
const CAP: Json = { passive: 20, active_safe: 20, active_noisy: 10 };
const STEPS: Json = { passive: 1, active_safe: 1, active_noisy: 2, intrusive: 2, destructive: 3 };
const POLICY = { always_gated_risks: ["intrusive", "destructive"], assisted: "all", semi_auto_gated_risks: ["active_noisy"], auto_gated_risks: [] };
const ENDED = ["stopped", "completed", "failed", "budget_exhausted"];

export function liveBackend({ target = "10.10.11.42", other = "10.10.11.58", slug = "htb-labs" } = {}) {
  let n = 0;
  const at = () => new Date(Date.UTC(2026, 11, 13, 8, 0, n)).toISOString();
  const intent = (type: string, risk: string, on: string, payload: unknown, rationale: string, scope = "in_scope") =>
    ({ intent_id: `in-${String(++n).padStart(4, "0")}`, type, risk, target: on, scope, payload, rationale, confidence: "medium" });
  const make = (id: string, status: string, more: Json = {}): Json => ({
    task_id: id, target, goal: "Map what the web server exposes", objective: "web", mode: "assisted", phase: "enum", status, scope: "in_scope", stop_requested: false,
    stop_reason: null, started_at: "2026-12-13T08:00:00Z", ended_at: null, stats: { intents_total: 7 }, active: !ENDED.includes(status),
    plan: { subgoals: [{ id: "SG-1", label: "Read the pages already found", status: "active", rationale: "" }, { id: "SG-2", label: "Look for more", status: "pending", rationale: "" }], current: "SG-1", version: 1 },
    approval_policy: POLICY,
    decisions: [], pending: [], events: [], nodes: [], edges: [], busy: 0, ...more,
  });
  const say = (t: Json, event: string, message: string, intent_id: string | null = null, level = "info") =>
    t.events.push({ id: (t.events.at(-1)?.id ?? 0) + 1, ts: at(), level, event, message, intent_id, context: {} });

  const job = make("task-1", "waiting_approval");
  job.pending = [
    intent("http_probe", "passive", target, { method: "GET", path: "/robots.txt" }, "The file may name more paths."),
    intent("http_probe", "passive", `http://${target}:8080/`, { method: "GET", path: "/robots.txt" }, "The file may name more paths."),
    intent("http_probe", "passive", other, { method: "GET", path: "/robots.txt" }, "The same server software answers here."),
    intent("dir_scan", "active_noisy", target, { wordlist: "medium", path: "/admin/" }, "The path answers with 401."),
    intent("login_check", "intrusive", target, { user: "admin", password: "[REDACTED]" }, "A password was found in the repository."),
    intent("file_write", "destructive", target, { method: "PUT", path: "/upload/test.txt" }, "The server lists PUT as allowed."),
    intent("port_check", "passive", "dev.lab.htb:8080", { protocol: "tcp" }, "The name appears on the start page.", "undecided"),
    intent("http_probe", "passive", "http://10.200.0.9/", { method: "GET", path: "/robots.txt" }, "A response redirects there.", "out_of_scope"),
  ];
  const node = (id: string, kind: string, label: string, state = "", payload: Json = {}) => ({ id, kind, ref_id: id.split(":")[1], label, state, payload });
  const edge = (src: string, dst: string, relation: string) => ({ src, dst, relation, meta: {} });
  const web = "asset:endpoint:http://10.10.11.42/";
  job.nodes = [
    node("goal:task-1", "goal", job.goal, "active"), node("intent:in-0000", "intent", "http_probe /", "completed"), node(web, "asset", "http endpoint /", "", { status: 200 }),
    node("finding:F-01", "finding", "Exposed .git directory", "open", { severity: "high", confidence: "medium" }),
    ...job.pending.slice(0, 5).map((p: Json) => node(`intent:${p.intent_id}`, "intent", p.type, "pending_approval")),
  ];
  job.edges = [edge("goal:task-1", "intent:in-0000", "plans"), edge("intent:in-0000", web, "produces"), edge("intent:in-0000", "finding:F-01", "produces"),
    ...job.pending.slice(0, 5).map((p: Json) => edge(`intent:${p.intent_id}`, web, "anchors"))];
  job.decisions = [{ intent_id: "in-0000", decision: "approved", decided_by: "operator", decided_at: "2026-12-13T08:00:00Z", note: null, type: "http_probe", risk: "passive", target }];
  say(job, "task.created", "Job started in mode assisted.");
  say(job, "intent.running", "http_probe", "in-0000");
  say(job, "intent.completed", "Answered with 200.", "in-0000");
  for (let i = 1; i <= 30; i++) say(job, "intent.attempt", `Read page ${i} of 30. Cookie session=[REDACTED]`);
  for (const p of job.pending) say(job, "intent.pending_approval", `awaiting approval: ${p.risk}`, p.intent_id, "warning");
  const done = make("task-0", "completed", { goal: "First look", ended_at: "2026-12-12T09:00:00Z", started_at: "2026-12-12T08:00:00Z" });
  const tasks = new Map<string, Json>([[job.task_id, job], [done.task_id, done]]);

  const summary = (t: Json) => {
    const { pending: _p, events: _e, nodes: _n, edges: _d, busy: _b, plan: _l, approval_policy: _a, decisions: _c, started: _s, ...rest } = t;
    return rest;
  };
  const advance = (t: Json) => {
    if (!t.busy || --t.busy > 0) return;
    if (t.stop_requested) finalise(t);
    else {
      for (const id of t.started ?? []) {
        say(t, "intent.completed", "Nothing new found.", id);
        for (const x of t.nodes) if (x.id === `intent:${id}`) x.state = "completed";
      }
      const k = t.nodes.length + 1;
      t.nodes.push(node(`asset:path:${k}`, "asset", `/found-${k}/`));
      t.edges.push(edge(`intent:${(t.started ?? ["in-0000"])[0]}`, `asset:path:${k}`, "produces"));
      Object.assign(t, { status: "waiting_approval", started: [] });
    }
  };
  const finalise = (t: Json) => {
    for (const p of t.pending) say(t, "intent.cancelled", "The job was stopped.", p.intent_id);
    Object.assign(t, { status: "stopped", active: false, ended_at: at(), pending: [] });
  };
  const groups = (t: Json) => {
    const sets = new Map<string, Json[]>();
    for (const p of t.pending) {
      const key = `${p.type} ${p.risk} ${JSON.stringify(p.payload)}${CAP[p.risk] ? "" : ` ${p.intent_id}`}`;
      sets.set(key, [...(sets.get(key) ?? []), p]);
    }
    return [...sets.values()].flatMap((all) => {
      const cap = CAP[all[0]!.risk] ?? 1;
      return Array.from({ length: Math.ceil(all.length / cap) }, (_, i) => all.slice(i * cap, (i + 1) * cap));
    }).map((m) => ({ type: m[0]!.type, risk: m[0]!.risk, steps_to_approve: STEPS[m[0]!.risk] ?? 3, effect: `${m[0]!.risk}: invented description of ${m[0]!.type}`, groupable: !!CAP[m[0]!.risk], count: m.length,
      members: m.map(({ type: _t, risk: _r, ...rest }) => rest) }));
  };

  function answer(method: string, url: string, body: Json = {}): Reply {
    const { pathname, searchParams } = new URL(url, "http://localhost");
    const [, , id, leaf] = pathname.split("/").filter(Boolean).map(decodeURIComponent);
    if (pathname === "/api/policy") return ok({ approval_policy: POLICY, modes: ["assisted", "semi_auto", "auto"], risk_order: Object.keys(STEPS) });
    if (!id) {
      if (method === "GET") return ok({ tasks: !searchParams.get("engagement") || searchParams.get("engagement") === slug ? [...tasks.values()].map(summary) : [] });
      const t = make(`task-${tasks.size + 1}`, "running", { target: body.target, goal: body.goal, objective: body.objective ?? "web", mode: body.mode ?? "assisted", busy: 2 });
      t.nodes = [node(`goal:${t.task_id}`, "goal", body.goal, "active")];
      t.pending = [intent("http_probe", "passive", body.target, { method: "GET", path: "/" }, "First request.")];
      say(t, "task.created", `Job started in mode ${t.mode}.`);
      tasks.set(t.task_id, t);
      return ok({ task_id: t.task_id, status: "running", mode: t.mode });
    }
    const t = tasks.get(id);
    if (!t) return missing;
    if (method === "GET") {
      if (!leaf) {
        advance(t);
        return ok({ ...summary(t), plan: t.plan, approval_policy: t.approval_policy, pending_approvals: t.pending.length, running_intents: t.status === "running" ? (t.started ?? []).length : 0, graph_counts: { nodes: t.nodes.length, edges: t.edges.length }, last_event_id: t.events.at(-1)?.id ?? 0 });
      }
      if (leaf === "events") {
        const after = Number(searchParams.get("after") ?? 0);
        const events = t.events.filter((e: Json) => e.id > after).slice(0, Number(searchParams.get("limit") ?? 500));
        return ok({ events, cursor: events.at(-1)?.id ?? after });
      }
      if (leaf === "console") {
        const after = Number(searchParams.get("after") ?? 0);
        const events = t.events.filter((e: Json) => e.id > after).slice(0, Number(searchParams.get("limit") ?? 500));
        const out = (e: Json, stream: string, text: string) => ({ id: e.id, ts: e.ts, stream, text });
        const lines = events.flatMap((e: Json) => e.event.startsWith("task.") ? [out(e, "system", e.message)]
          : e.event === "intent.completed" ? [out(e, "cmd", `$ invented-tool --target ${t.target} --password [REDACTED]`), out(e, "result", "-> ok exit 0 1.2s")]
          : e.event === "intent.attempt" || e.event.startsWith("approval.") ? [out(e, "log", e.message)] : []);
        return ok({ lines, cursor: events.at(-1)?.id ?? after });
      }
      if (leaf === "graph") return ok({ nodes: [...t.nodes], edges: [...t.edges] });
      if (leaf === "approvals") return ok({ groups: groups(t), pending_total: t.pending.length, job_scope: t.scope });
      if (leaf === "decisions") return ok({ decisions: [...t.decisions] });
      return missing;
    }
    if (ENDED.includes(t.status)) return conflict("the task has already ended");
    if (leaf === "stop") {
      const parked = t.status !== "running";
      Object.assign(t, { stop_requested: true, stop_reason: body.reason ?? null, busy: 2 });
      say(t, "task.stop_requested", "Stop requested.", null, "warning");
      if (parked) finalise(t);
      return ok({ task_id: id, stop_requested: true, reason: t.stop_reason, status: parked ? "stopped" : "stopping" });
    }
    if (t.stop_requested) return conflict("the task is stopping");
    if (t.status === "running") return conflict("a run is in progress");
    if (leaf === "resume") {
      Object.assign(t, { status: "running", active: true, busy: 2 });
      return ok({ task_id: id, status: "running" });
    }
    if (leaf === "decide") {
      const chosen = t.pending.filter((p: Json) => body.intent_ids.includes(p.intent_id));
      if (!chosen.length || chosen.length !== body.intent_ids.length) return conflict("an id is not awaiting a decision");
      if (chosen.length > (CAP[chosen[0].risk] ?? 1) || chosen.some((p: Json) => p.type !== chosen[0].type || p.risk !== chosen[0].risk || JSON.stringify(p.payload) !== JSON.stringify(chosen[0].payload))) return conflict("these ids cannot be decided together");
      t.pending = t.pending.filter((p: Json) => !chosen.includes(p));
      for (const p of chosen) {
        t.decisions.push({ intent_id: p.intent_id, decision: body.decision, decided_by: "operator", decided_at: at(), note: body.note ?? null, type: p.type, risk: p.risk, target: p.target });
        say(t, `approval.${body.decision}`, body.decision, p.intent_id);
        say(t, `intent.${body.decision}`, body.decision, p.intent_id);
        if (body.decision === "approved") say(t, "intent.running", p.type, p.intent_id);
        for (const x of t.nodes) if (x.id === `intent:${p.intent_id}`) x.state = body.decision === "approved" ? "running" : "denied";
      }
      const resumed = body.decision === "approved";
      if (resumed) Object.assign(t, { status: "running", active: true, busy: 2, started: body.intent_ids });
      return ok({ task_id: id, decided: chosen.length, decision: body.decision, resumed });
    }
    return missing;
  }
  return { answer, tasks, intent, say };
}
