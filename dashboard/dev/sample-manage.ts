// Development and tests only. A small stand-in for the management endpoints, which change what the read-only pages show.
// Shapes follow the contract, refusals follow the real server's words. It keeps everything in memory and looks nothing up.
import { answer, sample } from "./sample-api.ts";
import type { Reply } from "./sample-live.ts";

type Json = Record<string, any>;
const ok = (body: unknown): Reply => ({ status: 200, body });
const conflict = (detail: string): Reply => ({ status: 409, body: { error: "conflict", detail } });
const missing: Reply = { status: 404, body: { error: "not_found" } };
const NONE = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
const isIp = (v: string) => /^\d+\.\d+\.\d+\.\d+$/.test(v);

/** Invented runs for the target that has a sample report. */
const RUNS: Json[] = [
  { run_id: "R-20261211-2", command: "full", profile: "default", status: "completed", started_at: "2026-12-11T19:50:11Z", ended_at: "2026-12-11T20:14:03Z", duration_s: 1432, summary: { COMPLETED: 8, FAILED: 1 }, evidence_count: 14 },
  { run_id: "R-20261209-1", command: "recon", profile: null, status: "partial", started_at: "2026-12-09T10:00:00Z", ended_at: null, duration_s: null, summary: {}, evidence_count: 0 },
];
const UNITS: Json[] = [
  { module_id: "web.enum", unit_key: "tcp/80", state: "COMPLETED", attempts: 1, started_at: "2026-12-11T19:55:00Z", ended_at: "2026-12-11T19:55:09Z", duration_s: 9.4, detail: "4 paths found, login with [REDACTED]" },
  { module_id: "smb.enum", unit_key: null, state: "FAILED", attempts: 2, started_at: null, ended_at: null, duration_s: null, detail: null },
];

export function manageBackend() {
  // One report, so that a classification made here shows up in it.
  let marked: Json | undefined;
  const classify = (id: string, body: Json): Reply => {
    const own = ["confirmed_observation", "potential_vulnerability", "unverified_hypothesis", "false_positive", "requires_manual_validation", "clear"];
    if (!own.includes(body.classification)) return conflict(`classification must be one of ${own.join(", ")}`);
    const report = (marked ??= structuredClone(answer("/api/engagements/htb-labs/targets/10.10.11.42/report").body as Json));
    const lists: Json[][] = [...report.findings.groups.map((g: Json) => g.entries), report.findings.false_positives];
    const from = lists.find((l) => l.some((f) => f.id === id));
    const f = from?.find((x) => x.id === id);
    if (!from || !f) return missing;
    f.rule_classification ??= f.classification;
    f.analyst_classification = body.classification === "clear" ? null : body.classification;
    if (body.note) f.analyst_notes = body.note;
    f.classification = f.analyst_classification ?? f.rule_classification;
    from.splice(from.indexOf(f), 1);
    const group = report.findings.groups.find((g: Json) => g.classification === f.classification);
    if (f.classification === "false_positive") report.findings.false_positives.push(f);
    else if (group) group.entries.push(f);
    else report.findings.groups.push({ classification: f.classification, entries: [f] });
    return ok({ finding_id: id, classification: body.classification, effective_classification: f.classification, marked: true });
  };
  const overview = (answer("/api/engagements").body as Json).engagements as Json[];
  const load = (slug: string): Json => {
    const detail = structuredClone(answer(`/api/engagements/${slug}`).body as Json);
    const report = answer(`/api/engagements/${slug}/targets/${detail.targets[0]?.canonical}/report`).body as Json;
    const rules = [...(report.scope?.excludes ?? []), ...(report.scope?.includes ?? [])].map((r: Json) => ({ action: r.action, value: r.value, note: r.note ?? null }));
    return { detail, rules, archived: [], info: { description: null, authorisation_ref: null, valid_from: null, valid_until: null, validity: "active", max_safety: null } };
  };
  const all = new Map<string, Json>(overview.map((e) => [e.slug, load(e.slug)]));

  const covers = (rule: string, value: string) => rule === value || (rule.endsWith("/24") && isIp(value) && value.startsWith(rule.replace(/\d+\/24$/, "")));
  const decide = (e: Json, value: string) => {
    const hit = (action: string) => e.rules.find((r: Json) => r.action === action && covers(r.value, value));
    const out = hit("exclude");
    const include = hit("include");
    return { in_scope: !out && !!include, reasons: [out ? `excluded by exclude ${out.value}` : include ? `included by include ${include.value}` : "not covered by any include rule"], warnings: isIp(value) ? [] : ["hostname has no resolved addresses; an address is required before reconnaissance"] };
  };
  const include = (e: Json, value: string, note: string | null, action = "include") => {
    if (!e.rules.some((r: Json) => r.value === value && r.action === action)) e.rules.push({ action, value, note });
  };

  function get(path: string): Reply {
    const [, , slug, , target, leaf, more] = path.split("/").filter(Boolean).map(decodeURIComponent);
    if (path === "/api/engagements") {
      return ok({ engagements: [...all].map(([s, e]) => ({ ...(overview.find((o) => o.slug === s) ?? { open_findings_by_severity: NONE, last_activity: null, checked_targets: 0 }), slug: s, name: e.detail.name, targets: e.detail.targets.length })) });
    }
    const e = all.get(slug ?? "");
    if (!e) return missing;
    const rulesOf = (action: string) => e.rules.filter((r: Json) => r.action === action);
    if (!target) return ok(structuredClone({ ...e.detail, ...e.info, scope: { includes: rulesOf("include"), excludes: rulesOf("exclude") } }));
    const row = e.detail.targets.find((t: Json) => t.canonical === target);
    if (!row) return missing;
    const ran = !!row.last_run;
    const base = { engagement: slug, target };
    if (leaf === "history") {
      if (!more) return ok({ ...base, runs: ran ? RUNS : [] });
      const run = ran && RUNS.find((r) => r.run_id === more);
      if (!run) return missing;
      const { summary: _s, ...about } = run;
      return ok({ ...base, run: { ...about, safety_ceiling: "active_noisy", pinned_address: "10.10.11.42", modules: ["web.enum", "smb.enum"] }, units: UNITS });
    }
    if (leaf === "compare") {
      const given = sample("compare.sample.json");
      const none = (what: string) => ({ compared: false, reason: `only 0 run(s) with ${what}; nothing to compare yet` });
      return ok(ran ? { ...given, ...base } : { ...base, mode: "latest", summary: { counts: {}, lines: [], compared: [], no_changes: false },
        categories: { ports: none("port scan results"), services: none("service identification"), web: none("web enumeration"), findings: none("assessment") } });
    }
    if (leaf === "report" && more === "location") {
      const directory = `/home/operator/aiszxen/engagements/${slug}/targets/${target}/consolidated`;
      return ok({ ...base, directory, consolidated_enabled: true, exists: ran, files: ran ? [{ name: "report.md", format: "markdown", size: 18211, modified: "2026-12-11T20:14:05Z" }, { name: "report.html", format: "html", size: 64022, modified: "2026-12-11T20:14:05Z" }] : [], generate_hint: `python3 pentest.py -e ${slug} report ${target}` });
    }
    if (leaf === "report" && marked?.target.canonical === target) return ok(structuredClone(marked));
    const reply = answer(path);
    if (leaf !== "report") return reply.status === 404 ? missing : reply;
    const scope = { state: row.scope, excludes: rulesOf("exclude"), includes: rulesOf("include"), changed_since: [] };
    // A target without a sample report has a report that says nothing has run, as on the real server.
    return reply.status === 200 ? ok({ ...(reply.body as Json), scope: { ...(reply.body as Json).scope, includes: scope.includes, excludes: scope.excludes } })
      : e.added?.includes(target) ? ok({ engagement: { slug }, scope, target: { canonical: target, kind: row.kind, status: "active", checked: false, runs: [] } }) : reply;
  }

  function change(path: string, body: Json): Reply {
    const [, , slug, what, act] = path.split("/").filter(Boolean).map(decodeURIComponent);
    if (path.startsWith("/api/findings/")) return classify(slug!, body);
    if (!slug) {
      if (!body.slug) return conflict("slug is required");
      if (all.has(body.slug)) return conflict(`engagement '${body.slug}' already exists`);
      const info = { description: body.description ?? null, authorisation_ref: body.authorisation_ref ?? null, valid_from: body.valid_from ?? null, valid_until: body.valid_until ?? null, validity: "active", max_safety: null };
      all.set(body.slug, { detail: { slug: body.slug, name: body.name ?? body.slug, targets: [], coverage_summary: { open: 0, total: 0 }, recent_runs: [] }, rules: [], archived: [], info });
      return ok({ slug: body.slug, name: body.name ?? body.slug, authorisation_ref: info.authorisation_ref, validity: "active", created: true });
    }
    const e = all.get(slug);
    if (!e) return missing;
    const { detail, info } = e;
    const value = body.value ?? body.target;
    const row = detail.targets.find((t: Json) => t.canonical === value);
    if (!what) {
      if (body.valid_from > body.valid_until) return conflict("--valid-from must not be later than --valid-until");
      if (body.name) detail.name = body.name;
      for (const k of ["description", "authorisation_ref", "valid_from", "valid_until", "max_safety"]) {
        if (body[k]) info[k] = body[k];
        if (body.clear?.includes(k)) info[k] = null;
      }
      return ok({ slug, name: detail.name, authorisation_ref: info.authorisation_ref, validity: info.validity, max_safety: info.max_safety, updated: true });
    }
    if (what === "scope") {
      if (!value) return conflict("value is required");
      const action = body.exclude ? "exclude" : "include";
      if (act === "check") return ok({ engagement: slug, value, ...decide(e, value) });
      if (act === "remove") {
        if (!e.rules.some((r: Json) => r.value === value && r.action === action)) return conflict(`no ${action} rule '${value}' in engagement '${slug}'`);
        e.rules = e.rules.filter((r: Json) => r.value !== value || r.action !== action);
        return ok({ engagement: slug, value, action, removed: true });
      }
      include(e, value, body.note ?? null, action);
      return ok({ engagement: slug, value, action, added: true });
    }
    if (what !== "targets") return missing;
    if (!act) {
      const before = decide(e, value);
      if (!before.in_scope && body.add_to_scope && !before.reasons[0]!.startsWith("excluded")) include(e, value, "added with the target");
      const now = decide(e, value);
      if (!now.in_scope) return conflict(`${value} is out of scope for engagement '${slug}':\n  - ${now.reasons[0]}`);
      const kind = isIp(value) ? "ipv4" : "hostname";
      if (!row) detail.targets.push({ canonical: value, kind, status: "active", scope: "in_scope", checked: false, open_findings_by_severity: NONE, last_run: null });
      (e.added ??= []).push(value);
      return ok({ engagement: slug, canonical: value, kind, in_scope: true, added: true });
    }
    if (!row && !e.archived.includes(value)) return conflict(`target '${value}' is not registered in engagement '${slug}'`);
    if (act === "archive") {
      detail.targets = detail.targets.filter((t: Json) => t !== row);
      if (row) e.archived.push(value);
      return ok({ engagement: slug, canonical: value, archived: true, changed: !!row });
    }
    if (act === "repin") {
      if (!isIp(body.ip)) return conflict(`'${body.ip}' is not a single IP address`);
      include(e, body.ip, "re-pin via dashboard");
      return ok({ engagement: slug, canonical: value, address: body.ip, repinned: true });
    }
    return missing;
  }
  return { all, answer: (method: string, path: string, body: Json = {}): Reply => (method === "POST" ? change(path, body) : get(path)) };
}
