# Aiszxen Dashboard — API contract (foundations + read-only phase)

**Status:** authoritative for phase one. Derived from the engine's real report model
(`aiszx.reporting.builder.ReportBuilder.build`). The frontend builds against this and the
sample files in `./sample/`. The live/approval/Stop phase is **not** in this contract.

All responses are JSON (`application/json; charset=utf-8`). All text in every response has
already passed through the secret redactor server-side (see **Redaction**). The browser never
redacts and never scans content for secrets.

---

## Redaction model (read this first — it shapes every endpoint)

The engine has two tiers, and the dashboard derives status from *source*, never from content:

- **Report-derived content** → served through the redactor → **shown**. Everything in the
  endpoints below is report-derived and safe to display. Secret values appear as the mask
  string `"[REDACTED]"`.
- **Raw evidence files** (tool output, logs, screenshots on disk) → **never redacted** → the
  API lists them by type and count but does **not** return their bytes, except via the explicit
  **reveal** endpoint (phase 1b), which is audited. A filename may itself contain a secret, so
  raw files are listed by `kind` + `count`, not by name, until revealed.

UI wording rule: say **"Masked by the redactor."** Never claim content is secret-free.

---

## Enumerations (exact literals from the engine)

- `severity`: `"info" | "low" | "medium" | "high" | "critical"` (low→high order)
- `confidence`: `"low" | "medium" | "high"`
- `classification`:
  `"confirmed_observation" | "potential_vulnerability" | "requires_manual_validation" | "unverified_hypothesis" | "false_positive"`
- `finding.status`: `"open" | "not_reproduced"` (+ others; treat unknown as non-open)
- `scope` (per listed item, **tri-state** — the critic's blocker 3):
  `"in_scope" | "out_of_scope" | "undecided"`
  - `"undecided"` = the engine has no scope decision for it. Render as undecided; never as
    "not checked". (In the live phase, undecided items can never be approved.)
- `checked` (boolean): whether any module actually looked at the item. `checked:false` renders
  as "not yet checked" and is only ever shown for `scope:"in_scope"`.
- `risk` (actions — **live phase only**, listed here for completeness):
  `"passive" | "active_safe" | "active_noisy" | "intrusive" | "destructive"`
- `run.status`: `"completed" | "failed" | "running" | "partial" | "interrupted"` (lower-cased from the
  engine's `COMPLETED/FAILED/RUNNING/PARTIAL/INTERRUPTED`).
- `target.status` (engine): `"active" | "archived"` — that's all. A not-yet-run target is still
  `active`; "not yet checked" comes from `checked: false`, and "undecided" from `scope`, not status.
- `coverage` item `verdict`/`effective`:
  `"reported" | "needs_follow_up" | "no_issue_found" | "skipped" | "failed" | "incomplete" | "not_applicable" | "not_run" | "ruled_out"`.
  `effective` is the analyst `verdict` if set, else the run outcome. **`coverage.open` counts items whose
  effective is `failed`, `incomplete` or `needs_follow_up`, or that are stale** — not `not_run`.
- `evidence.kind`: `"raw" | "parsed" | "screenshot" | "log" | "supporting" | "report"`.

**G14 — unknown values pass through.** If the engine ever emits a value outside these lists, the server
sends it as-is; the UI should show it verbatim rather than hide or crash on it.

Severity and risk are **different scales** — never share a visual language.

---

## Endpoints — read-only phase

### `GET /api/engagements` — Overview
```jsonc
{
  "engagements": [
    {
      "slug": "htb-labs",
      "name": "HTB labs",
      "targets": 3,
      "checked_targets": 2,   // targets with at least one completed run (G6)
      "open_findings_by_severity": { "critical": 1, "high": 2, "medium": 3, "low": 0, "info": 1 },
      "last_activity": "2026-12-11T20:14:03Z"   // ISO-8601 UTC, or null if no runs
    }
  ]
}
```

### `GET /api/engagements/{slug}` — Engagement detail
```jsonc
{
  "slug": "htb-labs",
  "name": "HTB labs",
  "targets": [
    {
      "canonical": "10.10.11.42",
      "kind": "ipv4",
      "status": "active",
      "scope": "in_scope",
      "checked": true,     // has any run completed against it; false => "not yet checked"
      "open_findings_by_severity": { "critical": 1, "high": 1, "medium": 1, "low": 0, "info": 0 },
      "last_run": { "run_id": "R-20261211-2", "command": "full", "status": "completed",
                    "ended_at": "2026-12-11T20:14:03Z" }
    }
  ],
  // coverage_summary.total = one row per module-unit check (latest attempt across runs).
  // coverage_summary.open  = checks still open or stale (the engine's own count), NOT "issue found".
  "coverage_summary": { "open": 2, "total": 11 },
  "recent_runs": [
    { "run_id": "R-20261211-2", "command": "full", "profile": "default",
      "status": "completed", "started_at": "2026-12-11T19:50:11Z", "ended_at": "2026-12-11T20:14:03Z" }
  ]
}
```

### `GET /api/engagements/{slug}/targets/{target}/report` — Full target report
Returns the engine's report model (already redacted), with two dashboard enrichments. This is the
primary feed for the Target, Results, and Evidence pages. Full shape and a worked example:
**`./sample/target-report.sample.json`**. Top-level keys: `schema_version`, `meta`, `engagement`,
`scope`, `target`, `hosts`, `ports`, `services`, `enumeration`, `web`, `evidence`, `findings`,
`scales`, `attack_surface`, `investigation`, `coverage`, `summary`, `limitations`.

Enrichments and safety transforms the dashboard applies (not in the raw engine model):
- **`scope.state`** — the tri-state (`in_scope` / `out_of_scope` / `undecided`). The engine's own
  `scope.decision.in_scope` is only boolean; `state` is where "undecided" lives (an unresolved
  hostname, or no scope decision). Render from `scope.state`, not from `decision.in_scope`.
- **`target.checked`** (G17/G20) — boolean: the target has at least one **completed** run. Same
  meaning everywhere it appears (engagement-detail per-target `checked`, overview `checked_targets`):
  a target with only a failed or still-running run is **not** checked (no coverage), so it reads
  "not yet checked", never "0 findings".
- **`ports.entries[].scope` / `.checked`** — each port carries the tri-state **inherited from the
  target** (so a port under an in-scope target is `in_scope`, even when uncertain/unprobed — see
  `udp/161` in the sample, G19) and a `checked` boolean (a service was identified on it).
- **Finding evidence carries `file_count`, never `files`.** A raw file name may itself be a secret,
  so the server replaces the path list with a count. Opening files is reveal (1b).
- The `evidence` section's entries have **no `path`** (same reason); use the evidence endpoint.
- **`web.screenshots[]` carry no `path`** (G18) — a screenshot's on-disk filename can itself be a
  secret, so only the author-written `description` is served; the image is reveal (1b). Note
  `web.resources[].path` is a discovered **URL** path, not a file, and *is* shown.

`scope` detail fields (shown read-only; all already redacted):
- **`scope.decision`** — the engine's decision object: `{ in_scope: bool, reasons: [string] }`.
- **`scope.at_execution`** (G15) — a **list**, one record per run (`{ run_id, in_scope, rules_changed }`),
  not a boolean. The UI need not show it.
- **`scope.changed_since`** (G15) — a **list** of run ids whose rules differed from the current scope;
  empty list means unchanged (it is not a boolean).
- Other descriptive fields present and safe to show if useful: `web.technologies`,
  `scope.decision.reasons`, `target.notes`, `engagement.rules_of_engagement` (G18).

### `GET /api/engagements/{slug}/targets/{target}/findings` — Results (convenience, filterable)
Same finding objects as `report.findings.groups[].entries`, flattened, with query filters for
the Results page. The severity × confidence matrix lives in `report.scales.matrix` and drives the
filter grid.
- Query: `?severity=high&confidence=high&classification=confirmed_observation` (all optional, repeatable).
- `matrix` is a **list of per-severity rows** ordered `critical → info`; each row has the three
  confidence columns plus `total`. (Not a nested object — this mirrors the engine exactly.)
- **What the matrix counts:** open findings that are not false positives — i.e. the four shown
  classifications (`confirmed_observation`, `potential_vulnerability`, `requires_manual_validation`,
  `unverified_hypothesis`). This is exactly the set the **unfiltered** findings endpoint returns, so
  `sum(row.total for row in matrix)` equals the unfiltered `open_count`. Filtering narrows the list;
  the matrix always shows the unfiltered totals (it is the filter control, not a filtered result).
```jsonc
{
  "findings": [ /* finding objects — see sample */ ],
  "matrix": [
    { "severity": "critical", "low": 0, "medium": 0, "high": 0, "total": 0 },
    { "severity": "high",     "low": 0, "medium": 0, "high": 1, "total": 1 }
    // ... medium, low, info
  ],
  "open_count": 3
}
```

### `GET /api/engagements/{slug}/targets/{target}/evidence` — Evidence index
Worked example: **`./sample/evidence.sample.json`**. `kind` is the engine's evidence enum:
`raw | parsed | screenshot | log | supporting | report`.
```jsonc
{
  "from_report": [
    { "id": "ev_1", "kind": "parsed", "sha256": "3a1f…", "size": 2048, "description": "gobuster content discovery" }
  ],
  "raw_files": [
    { "id": "kind_raw",        "kind": "raw",        "count": 4, "revealable": true },
    { "id": "kind_screenshot", "kind": "screenshot", "count": 2, "revealable": true }
  ]
}
```
The Evidence page **opens on `from_report`** so it is never blank. `raw_files` are grouped by
`kind` with a `count` only — no names or paths; their bytes come from reveal (1b).

### `POST /api/.../evidence/{id}/reveal` — phase **1b** (needs operator identity)
Returns the raw file(s) for one evidence id and writes an audit entry (actor = the engine's
operator identity). Until 1b lands, raw files are listed but not openable. Reviewer sessions
never get this endpoint; the server must refuse it for them.

---

## Contract gap resolutions (G1–G14)

G1–G5 (settle-first) and the sample notes are **fixed** in this contract and the samples:
- **G1** finding evidence carries `file_count`, never `files`; enumeration units carry `evidence_count`;
  the evidence index drops `path`. No raw file name reaches the browser.
- **G2** engagement-detail targets have `checked`. **G3** report carries `scope.state` tri-state.
- **G4** `scales.matrix` counts open, non-false-positive findings == the unfiltered findings set.
- **G5** `coverage.open` defined above (failed/incomplete/needs_follow_up/stale; not `not_run`).

G6–G13 are **deferred within phase one** (each has a non-inventing fallback; nothing blocks the build):
- **G6** overview now carries `checked_targets`. Top-result confidence and a live job-state are out
  (job-state belongs to the live phase).
- **G7** include/exclude rules are on the **target** report (`scope.includes` / `scope.excludes`);
  per-engagement confidence and "partly checked" are deferred.
- **G8** raw files stay `kind` + `count`; size/time/run are withheld until reveal (deliberate — they
  can correlate back to a file and aren't needed for the index).
- **G9** evidence is a target-level list; per-finding linkage is deferred (findings carry their own
  `evidence[].file_count`).
- **G10** no reviewer/operator mode in phase one; everyone sees the read-only document layout, no
  downloads. Role handling arrives with reveal (1b) + downloads.
- **G11** operator report download (MD/HTML/JSON) is deferred to the role pass. The engine already
  renders all three, so it is cheap to add then.
- **G12** each finding carries its current `analyst_classification` / `analyst_notes`; verdict *history*
  / a decision margin is deferred.
- **G13** the shapes of `hosts`, `enumeration`, `limitations`, `false_positives`, `not_reproduced`,
  `stale_warning` and `summary.changes` are now populated in `target-report.sample.json`.
- **G14** enum values are listed above; unknown values pass through as received.

**Clarification (sample note):** `checked` on a port means a service was identified on it. A finding can
exist on a port whose service-enumeration module has not run (`coverage … not_run`) — findings also come
from recon and scripts, so "has a finding" and "fully enumerated" are independent.

G15–G19 (found during the read-only frontend build) are **fixed** in the contract above and the samples:
- **G15** `scope.at_execution` and `scope.changed_since` are **lists**, not booleans (documented and
  corrected in the sample).
- **G16** the overview sample now carries `checked_targets` (matching the endpoint, G6).
- **G17** the target report now carries `target.checked`.
- **G18** `web.screenshots[]` is stripped of its filesystem `path` (a filename can be secret); the other
  previously-undocumented fields (`web.technologies`, `scope.decision.reasons`, `target.notes`,
  `engagement.rules_of_engagement`) are redacted text, safe to show, now documented.
- **G19** ports inherit the target's scope; the sample's `udp/161` is `in_scope` (not `undecided`).
- **G20** `checked` (per-target and `checked_targets`) means **at least one completed run** — one
  definition everywhere; failed-only / still-running targets are not checked. The engine stores run
  status uppercase (`COMPLETED`); the server lower-cases it in `last_run.status`.

## Live phase — read model + Stop (implemented; polling, not SSE)

Watch and stop a run; approving/deciding and starting a run are **not** here yet. Clients poll
`/events` with a cursor; there is no SSE. All text/payloads are redacted.

- `GET /api/tasks[?engagement=&target=]` → `{ "tasks": [ { task_id, target, goal, objective, mode,
  phase, status, stop_requested, stop_reason, started_at, ended_at, stats, active } ] }`.
  `status`: `created | running | waiting_approval | stopped | completed | failed | budget_exhausted`.
- `GET /api/tasks/{id}` → the summary above plus `plan`, `pending_approvals` (count),
  `graph_counts` `{nodes, edges}`, and `last_event_id` (poll cursor).
- `GET /api/tasks/{id}/events?after=<id>&limit=<=500` → `{ "events": [ { id, ts, level, event,
  message, intent_id, context } ], "cursor": <id> }`. Poll with `after = last cursor`.
- `GET /api/tasks/{id}/graph` → `{ "nodes": [...], "edges": [...] }` (the exploration graph).
- `GET /api/tasks/{id}/approvals` → **read-only** grouped view: `{ "groups": [ { type, risk,
  steps_to_approve, groupable, count, members:[{intent_id, target, confidence, rationale, payload}] } ],
  "pending_total", "note" }`. Groups split at the risk cap (passive/active_safe ≤20, active_noisy ≤10;
  intrusive/destructive/unknown never grouped) and are computed on the true payload.
  - **Replaced / expired requests (G-live):** `/approvals` is the authoritative set of what is
    currently awaiting a decision. Each `intent_id` is immutable; if an action changes, the engine
    supersedes the old intent (it leaves `pending`) and issues a NEW intent with a NEW id. The client
    MUST reconcile its cards against each poll of `/approvals`: an `intent_id` it was showing that is
    no longer present was superseded or already decided — retire that card, don't carry a stale one.
    `decide` independently refuses any id not currently awaiting a decision (409), so a stale approval
    can never take effect even if the client races. (There is no separate "revealed/continue" audit
    event in this phase: approval payloads are already masked text, not withheld content — withheld
    raw content and its audited reveal/continue belong to phase 1b.)
- `POST /api/tasks/{id}/stop` body `{ "reason"?: string }` → `{ task_id, stop_requested: true,
  reason, status: "stopping" }`. 404 unknown task; **409** if the task is already terminal.

### Execution (implemented — these run intrusive actions)

The engine stays in charge: a run executes in the background with the approval gate on. Auto-run tier
is chosen per job by `mode` and is still bounded by the engagement's config ceiling (never intrusive/
destructive automatically). Human-tier intents park at `waiting_approval`; the operator decides, then
the run resumes to execute the approved ones.

- `POST /api/tasks` body `{ engagement, target, goal, objective?, mode? }` → `{ task_id, status:
  "running", mode }`. `mode`: `assisted` (default — every action gated), `semi_auto`, `auto`.
  **409** on scope/validity/authorisation refusal (not a crash).
- `POST /api/tasks/{id}/resume` → `{ task_id, status: "running" }`. 404 unknown; 409 if terminal,
  stopping, or already running.
- `POST /api/tasks/{id}/decide` body `{ intent_ids: [...], decision: "approved"|"denied", note? }` →
  `{ task_id, decided, decision, resumed }`. A single id or a group; a group must share one type and
  one risk, must be a groupable risk, and must be within its cap. **409** while the task is stopping,
  while a run is in progress, or if an id is not awaiting a decision. On approve, the run resumes to
  execute. Decisions are recorded with the operator identity and audited.

## Explicitly NOT in this phase (will 404 / not exist yet)

- Risk plates UI, and the Settings page (the per-job `mode` already carries the auto-run choice).
- Reviewer downloads (buttons absent **and** the server refuses such requests).
- SSE/WebSocket streaming (the live view polls `/events`).

## Conventions

- Timestamps: ISO-8601 UTC, `null` when absent.
- Unknown-target or unknown-engagement: `404` with `{ "error": "not_found" }`.
- The frontend must tolerate any section being empty (e.g. a target with no findings, no web,
  no services) — the sample covers the populated case; also test the empty case.
