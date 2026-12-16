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
  `"reported" | "needs_follow_up" | "no_issue_found" | "inconclusive" | "skipped" | "failed" | "incomplete" | "not_applicable" | "not_run" | "ruled_out"`.
  `effective` is the analyst `verdict` if set, else the run outcome. **`coverage.open` counts items whose
  effective is `failed`, `incomplete`, `inconclusive` or `needs_follow_up`, or that are stale** — not `not_run`.
  `inconclusive` means the check completed but could not be fully performed (the module set its
  `inconclusive` flag, e.g. an HTTP probe that parsed no response); it is distinct from `no_issue_found`.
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
  // editable metadata (G28) — the values the edit form shows and changes. Any may be null.
  "description": "Hack The Box lab engagement",
  "authorisation_ref": "LOA-2026-014",
  "valid_from": "2026-12-01T00:00:00Z",
  "valid_until": "2026-12-31T23:59:59Z",
  "validity": "active",          // active | not_yet_valid | expired | archived
  "max_safety": "active_noisy",  // null, or: passive | active_safe | active_noisy | intrusive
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
    // Archived targets are NOT listed here. Re-adding an archived target (POST .../targets)
    // reactivates it — that is how the GUI "restores" one.
  ],
  // scope rules (G27) — shown here so an engagement with no active targets can still display/edit them.
  "scope": {
    "includes": [ { "action": "include", "type": "cidr", "value": "10.10.11.0/24", "note": null } ],
    "excludes": [ { "action": "exclude", "type": "ip", "value": "10.10.11.1", "note": "gateway" } ]
  },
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

### `GET /api/engagements/{slug}/targets/{target}/history` — past runs (list)
`{ engagement, target, runs: [ { run_id, command, profile, status, started_at, ended_at,
duration_s, summary, evidence_count } ] }`. **`summary`** (G35) is the run's own count map, and its
**keys depend on the command** — for a scan they are module-execution states (`COMPLETED`, `FAILED`, …);
for `report` they are `{ findings, files }`; for `assess`, `{ findings, … }`. It is **not** a fixed
`{state: count}` map, and not the per-unit list (that is the detail endpoint's `units`). Render it
generically (label → count). `profile` is `null` when the command has none (`report`/`assess`) — never
the literal `"-"`. Safe fields only — no workspace path, no per-attempt output. Mirrors `history TARGET`.
Empty `runs` ⇒ "No runs yet".

### `GET /api/engagements/{slug}/targets/{target}/history/{run_id}` — one run, in detail
`{ engagement, target, run: { run_id, command, profile, status, started_at, ended_at, duration_s,
safety_ceiling, pinned_address, modules, evidence_count }, units: [ { module_id, unit_key, state,
attempts, started_at, ended_at, duration_s, detail } ] }`. `detail` is a **redacted** one-line
outcome. Filesystem paths and raw attempt output are deliberately omitted (that is evidence, behind
the reveal flow). `404` if the run id is unknown for the target.

### `GET /api/engagements/{slug}/targets/{target}/compare[?from=&to=]` — run-to-run diff
Mirrors `report compare`, but **read-only**: it does not write a compare artifact to disk. Without
`from`/`to` it compares the two most recent runs per category (`mode: "latest"`); with both it compares
those two explicitly (`mode: "explicit"`), ordering them oldest→newest by start time. The whole diff is
redacted. A full worked example — all four categories compared, with at least one entry in every list — is
in **`./sample/compare.sample.json`** (generated from seeded data, not hand-written). Shape (G30/G34):

```jsonc
{
  "engagement": "...", "target": "...",
  "mode": "latest" | "explicit",
  "categories": {
    // A category is COMPARED only when two runs each have that category's data. Each run reference is
    // { run_id, command, profile, started_at }. ports/services/web compare recon runs; findings compares
    // the two most recent `assess` runs (so a category's from/to run_ids may differ from another's).
    "ports": { "compared": true, "from": {run}, "to": {run},
               "opened":  [ { "protocol", "port", "state" } ],   // open in `to`, not in `from`
               "closed":  [ { "protocol", "port", "state" } ],   // open in `from`, not in `to`
           "not_observed": [ { "protocol", "port", "state" } ],  // open in `from`, absent from `to`, and the
                                                                // two runs scanned different TCP ranges (so "closed"
                                                                // would overstate); present only in that case
               "state_changed": [ { "protocol", "port", "before", "after" } ],  // before/after are state strings
               "protocols": ["tcp" | "udp"], "notes": [string] },
    "services": { "compared": true, "from": {run}, "to": {run},
                  // new/removed: one service each. `service` is the "proto/port" key; the rest are nmap
                  // service fields (any may be null).
                  "new":     [ { "service", "name", "product", "version", "extrainfo", "tunnel" } ],
                  "removed": [ { "service", "name", "product", "version", "extrainfo", "tunnel" } ],
                  // changed: `changes` holds ONLY the fields that differ (subset of name/product/version/
                  // extrainfo/tunnel), each { before, after }. version_changed = product or version differed.
                  "changed": [ { "service", "changes": { "<field>": { "before", "after" } }, "version_changed" } ],
                  "notes": [string] },
    "web": { "compared": true, "from": {run}, "to": {run},
             "endpoints_new":     [ "<url>" ],   // endpoints_new/removed are bare URL strings
             "endpoints_removed": [ "<url>" ],
             // endpoints_changed: `changes` = subset of status_code/title/server/location that differ.
             "endpoints_changed": [ { "url", "changes": { "<field>": { "before", "after" } } } ],
             // technologies_* present ONLY when whatweb completed in both runs (else a note says so).
             "technologies_new":     [ { "endpoint", "name", "version" } ],   // version may be null
             "technologies_removed": [ { "endpoint", "name", "version" } ],
             "technologies_changed": [ { "endpoint", "name", "before", "after" } ],  // before/after are versions
             // resources_* present ONLY when content discovery completed in both runs (else a note). Bare URLs.
             "resources_new":     [ "<url>" ],
             "resources_removed": [ "<url>" ],
             "notes": [string] },
    "findings": { "compared": true, "from": {run}, "to": {run},
                  // new/not_reproduced: one finding each, briefed. `where` = service key ("tcp/443") or a
                  // target URL. No evidence file names/paths are carried (see note below).
                  "new":            [ { "id", "title", "severity", "confidence", "classification", "where" } ],
                  "not_reproduced": [ { "id", "title", "severity", "confidence", "classification", "where" } ],
                  // changed: `changes` = subset of severity/confidence/classification that differ, each
                  // { before, after }. (This is the ASSESSMENT verdict, NOT an analyst's mark — see below.)
                  "changed": [ { "id", "title", "changes": { "<field>": { "before", "after" } } } ] },
    // When a category cannot be compared it carries ONLY a reason, never partial diff arrays:
    "<category>": { "compared": false, "reason": "only 0 run(s) with service identification; nothing to compare yet" }
  },
  "summary": {
    "counts": { "ports.opened": 1, "services.new": 1, ... },  // flat <category>.<key> → count, compared categories only
    "lines": ["1 newly open port(s)", ...],                   // human summary, empty when nothing changed
    "compared": ["ports", "services", "web", "findings"],     // which categories were compared
    "no_changes": false                                       // true iff something was compared but every diff is empty
  }
}
```

A category is **not compared** when fewer than two runs carry its data (`reason` begins `"only N run(s) with …"`),
or — in explicit mode — when a named run lacks that category (`reason`: `"run(s) <id> have no …"`). `notes` warns
of coverage caveats (a protocol scanned in only one run, differing profiles, incomplete units, or whatweb/content
discovery not run in both). **Errors:** an unknown `from`/`to` run id → `404`; supplying only one of `from`/`to`
(both or neither required) → `409`.

**Findings detail (G34):** `new`/`not_reproduced` entries carry `severity` (`info|low|medium|high|critical`),
`confidence` (`low|medium|high`) and `classification` (the five-value rule vocabulary). A `changed` entry reports
any of **severity, confidence, classification** that differ — `changes` contains only the subset that actually
changed. This is the **assessment verdict** recorded by the engine, **not** an analyst's `mark`: an analyst
classification set via `POST /findings/{id}/mark` lives in a separate column and does **not** appear here or count
as a change. **No raw evidence file name or path is present in any `/compare` entry** — the comparator never
selects a finding's `evidence` list, and `where`/`location`/web URLs are target-facing (host/port/URL), the same
sanitised values `/report` already shows; the whole response is additionally run through the redactor (G1/G18).

### `GET /api/engagements/{slug}/targets/{target}/report/location` — where report files live
`{ engagement, target, directory, consolidated_enabled, exists, files: [ { name, format, size,
modified } ], generate_hint }`. The dashboard does **not** generate reports (export is CLI-only); this
read-only endpoint tells the operator **where** the CLI writes a target's reports — the stable
`consolidated/` latest-view directory — and lists any report files already there (no contents).
`generate_hint` is the exact CLI command to produce them, shown verbatim — it names the engagement
(`-e <slug>`) always, and prepends `--data-dir <path>` whenever the dashboard is serving a **non-default**
data directory, so pasting the hint reaches the **same** workspace the dashboard reads rather than a fresh
default one (B1). Shape: `python3 pentest.py [--data-dir <path>] -e <slug> report <target>`. `directory` is
an **absolute** path and is always present (even when `exists` is false and `files` is empty — the dir is
created on first report). `format` ∈ `markdown | html | json`. Report files are the sanitised deliverable
(`report.md`/`.html`/`.json`), so their names and this workspace path are safe to show — it is the
operator's own machine, and the CLI prints the same path. Show it in the UI (e.g. the console/output
area) so the browser surfaces the location the way the terminal does.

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

G30–G33 (found during the phase-2 frontend build) are **fixed** in the contract above and the samples:
- **G30** the full `/compare` response is documented above and in `./sample/compare.sample.json`
  (generated from seeded data, not hand-written): `mode`, per-category `compared`/diff/`reason`, and the
  flat `summary`. A not-compared category carries only a `reason` — never partial diff arrays.
- **G34** the per-entry fields of every services/web/findings list are now documented above (no more
  `[...]`), including how `changed` gives `{ before, after }` per field; the sample compares **all four**
  categories with ≥1 entry in every list. Findings `changed` spans severity/confidence/classification;
  an analyst `mark` is NOT reflected. Confirmed no evidence file name/path is carried in any entry.
- **G31** `mark`: an omitted/blank `note` is kept (`COALESCE`); `"clear"` drops only the classification;
  `finding_id` is globally unique, so the mark path carries no engagement/target.
- **G32** `history`/`history/{run_id}`: unit `state` ∈ `PENDING | RUNNING | COMPLETED | FAILED | SKIPPED |
  INTERRUPTED | RECOVERY_REQUIRED`; `modules` is a list of module-id strings; `duration_s` may be `null`;
  run `status` is lower-cased (same convention as `last_run.status`).
- **G33** `/report/location`: `directory` is **absolute** and always present (even when `exists` is
  false); report file names come from the engine as `report.<ext>`; `generate_hint` is the exact,
  copy-pasteable CLI command (see B1 above).
- **G35** `/history` list: the per-run count field is named **`summary`** (not `units` — that name is
  the detail endpoint's per-unit list) and its keys are **command-dependent** (scan = module-execution
  states; `report` = `{findings, files}`; etc.), so render it generically. `profile` is normalised to
  `null` for commands with none (`report`/`assess`); the endpoint never returns the engine's `"-"`
  sentinel. Same normalisation on the detail endpoint's `run.profile`.

**Bugs found in review and fixed (B1/B2):**
- **B1** `/report/location` `generate_hint` now includes `-e <slug>` always and `--data-dir <path>` when
  the served data directory is non-default, so the hint reaches the same workspace (it previously named
  neither and could point the CLI at a different default workspace).
- **B2** `/compare` now answers `404` for an unknown run id (was `500`) and `409` when only one of
  `from`/`to` is supplied (was `500`).

## Live phase (implemented; polling, not SSE)

Watch, decide approvals, and stop a run. Clients poll `/events` with a cursor; there is no SSE. All
text/payloads are redacted. A full worked example of every live shape is in **`./sample/live.sample.json`**.

### Enum vocabularies (exact)
- **task.status**: `created | running | waiting_approval | stopped | completed | failed | budget_exhausted`.
  Terminal: `stopped`, `completed`, `failed`. `budget_exhausted` is resumable (raise the budget, then
  resume/continue). `active` (a boolean in the summary) is true for `created | running | waiting_approval`.
- **task.phase**: `recon | enum | attack | validation | post | reporting`.
- **mode**: `assisted | semi_auto | auto`.
- **objective**: `full | web | credentials | ad | custom`.
- **risk** (low→high): `passive | active_safe | active_noisy | intrusive | destructive`.
- **confidence**: `low | medium | high`.
- **scope** (tri-state, same as read phase): `in_scope | out_of_scope | undecided`.
- **intent state** (internal; you mostly see it via events): `proposed | pending_approval | approved |
  running | completed | failed | denied | cancelled | superseded`.
- **graph node.kind**: `goal | asset | intent | fact | finding`. **edge.relation**: `plans | anchors |
  requires | produces | supports | contradicts`. `node.state` is a free-form lifecycle string (may be
  `""`, an intent/asset state, or `approved`/`denied` on an intent node).
- **event.level**: `info | warning`. **event.event** names: `task.created`, `task.stop_requested`,
  `intent.proposed`, `intent.pending_approval`, `intent.approved`, `intent.running`, `intent.completed`,
  `intent.failed`, `intent.denied`, `intent.cancelled`, `intent.superseded`, `intent.attempt`,
  `intent.preconditions`, `approval.approved`, `approval.denied`. So an intent is **proposed** by
  `intent.proposed`, **started** by `intent.running`, **finished** by `intent.completed`, **failed** by
  `intent.failed`, **approved**/**denied** by `intent.approved`/`intent.denied` (and `approval.*`, whose
  `context` carries `{actor, note}`). Unknown future event/level values pass through as received.

### Read model
- `GET /api/tasks[?engagement=&target=]` → `{ "tasks": [ <summary> ] }`. **summary** = `{ task_id,
  target, goal, objective, mode, phase, status, scope, stop_requested, stop_reason, started_at,
  ended_at, stats, active }`. `scope` is the task's engagement-target scope (per-action scope is on each
  approval member; see `/approvals`). `stats` is a free-form object of engine counters (optional keys).
- `GET /api/tasks/{id}` → the summary **plus** `plan`, `pending_approvals` (count), `running_intents`
  (count of actions currently executing, G24/G25), `approval_policy`, `graph_counts` `{nodes, edges}`,
  `last_event_id` (poll cursor).
  - **plan** = `{ subgoals: [ { id, label, status, rationale } ], current: <id|null>, version: <int> }`;
    subgoal `status`: `pending | active | done | abandoned`.
  - **approval_policy** = `{ always_gated_risks: [risk], assisted: "all"|"none", semi_auto_gated_risks:
    [risk], auto_gated_risks: [risk] }` — what still needs asking (frontend Q4/G26). **Hard floor first:**
    `always_gated_risks` (`["intrusive","destructive"]`) are gated in **every** mode regardless of the
    other fields — the engine enforces this in `validator.approval_required` before any per-mode check,
    so intrusive/destructive **never** auto-run even when `auto_gated_risks` is empty (the common
    default). Then per mode: `assisted` gates everything when `"all"`; `semi_auto` also gates the risks
    in `semi_auto_gated_risks`; `auto` also gates the risks in `auto_gated_risks`. **Compute "runs
    without asking" as the risks NOT in `always_gated_risks ∪ <mode's list>`** — do not read a field in
    isolation. (Separately, `allow_*` config decides whether an intent type is permitted to exist at all.)
- `GET /api/policy` → `{ approval_policy, modes: [mode], risk_order: [risk] }` — the same policy
  **without a task** (G23), so the start form can preview what each mode runs without asking.
- `GET /api/tasks/{id}/events?after=<id>&limit=<=500` → `{ "events": [ { id, ts, level, event, message,
  intent_id, context } ], "cursor": <id> }`. `id` is a monotonic integer; poll with `after = cursor`.
  `intent_id` may be null; `context` is a small object (e.g. `{actor, note}` on `approval.*`).
- `GET /api/tasks/{id}/console?after=<id>&limit=<=500` → `{ "lines": [ { id, ts, stream, text } ],
  "cursor": <id> }` — the run as **terminal lines**, for the in-browser output console. The same
  verbose narration the CLI prints (`progress` events, verbatim) plus, for each attempt, a `$ <cmd>`
  line (the already-redacted argv, exactly as the engine stored it) and a `-> <status> exit <n> <t>s`
  result line; approvals and task lifecycle appear as single lines. Everything is redacted; raw tool
  stdout/stderr is **not** streamed (it is file evidence, revealed via the evidence flow, not here).
  `stream` ∈ `system | log | cmd | result`. Cursor-polled like `/events`: a `line.id` is its source
  event id (an attempt yields two lines sharing that id), `cursor` is the last event id, so
  `after = cursor` never re-sends a line. It is **read-only** — a view of the run, never an input to it.
- `GET /api/tasks/{id}/graph` → `{ "nodes": [ { id, kind, ref_id, label, state, payload } ], "edges":
  [ { src, dst, relation, meta } ] }`. An intent node's `ref_id` is the `intent_id`; node `id` is like
  `intent:<id>`, `asset:<kind>:<key>`, `goal:<task_id>`. Edges reference node `id`s.
- `GET /api/tasks/{id}/approvals` → grouped view: `{ "groups": [ { type, risk, steps_to_approve,
  effect, groupable, count, members:[{ intent_id, target, scope, confidence, rationale, payload }] } ],
  "pending_total", "job_scope" }`.
  - `payload` is an **object** (typed action parameters), not a string. `target` is a free string
    identifying the action's target — it may be a canonical engagement target, a `host:port`, or a URL.
  - **`members[].scope` is the scope of that action's OWN target** (G21), evaluated against the
    engagement's scope policy — so an action aimed at a different or unregistered host reads
    `out_of_scope`/`undecided` even though the job is in scope. Refuse Approve on anything not
    `in_scope`. The top-level **`job_scope`** is the run's engagement-target scope (renamed from
    `scope` to avoid confusion with per-action scope). Hostname targets are matched against hostname
    rules only (no DNS in the request); an undecidable host is `undecided`, never silently trusted.
  - **`effect`** is a short description of what the action type does (G24), from the engine's intent-type
    registry — use it to tell the operator the expected effect without decoding the payload.
  - Groups split at the risk cap (passive/active_safe ≤20, active_noisy ≤10; intrusive/destructive/
    unknown never grouped). **One `groups[]` entry guarantees the SAME true payload for every member**
    (grouping key = type + risk + payload), and `decide` re-checks that exact guarantee (Q7). Members of
    one group therefore share a payload and differ only by `target` (and so possibly by per-member scope).
  - **Replaced / expired requests:** `/approvals` is the authoritative set awaiting a decision. Each
    `intent_id` is immutable; a changed action supersedes the old intent (it leaves pending) and issues
    a NEW id. Reconcile cards against each poll — an id no longer present was superseded or decided;
    retire that card. `decide` refuses any non-pending id (409), so a stale approval can never take
    effect. (No reveal/continue audit this phase: payloads are masked text, not withheld content;
    withheld raw content and its audited reveal belong to phase 1b.)
- `GET /api/tasks/{id}/decisions` → `{ "decisions": [ { intent_id, decision, decided_by, decided_at,
  note, type, risk, target } ] }`, oldest-recorded first. After a lost reply, look an `intent_id` up
  here to see what was recorded and by whom (frontend Q9), then reconcile — don't re-decide.

### Execution (these run intrusive actions through the engine's approval gate)

The engine stays in charge: a run executes in the background with the approval gate on. Auto-run tier
is chosen per job by `mode` (see `approval_policy`); intrusive/destructive never run automatically.
Human-tier intents park at `waiting_approval`; the operator decides, then the run resumes.

- `POST /api/tasks` body `{ engagement, target, goal, objective?, mode? }` → `{ task_id, status:
  "running", mode }`. `goal` is **free text** (operator's objective in words); `objective` is the
  enum above (default `web`) selecting the engine's playbook; `mode` default `assisted`.
  **409** on scope/validity/authorisation refusal (e.g. missing authorisation reference) — not a crash.
- `POST /api/tasks/{id}/resume` → `{ task_id, status: "running" }`. 404 unknown; 409 if terminal,
  stopping, or already running.
- `POST /api/tasks/{id}/decide` body `{ intent_ids: [...], decision: "approved"|"denied", note? }` →
  `{ task_id, decided: <int count>, decision, resumed: <bool> }`. A single id or a group; a group must
  share one type, one risk AND one payload, be a groupable risk, and be within its cap. **All-or-
  nothing**: every id is validated before any is recorded, so a group is never partly applied. **409**
  while the task is stopping, while a run is in progress, or if an id is not awaiting a decision; **404**
  if an id is unknown on the task. On approve the run resumes to execute. Each decision is recorded with
  the operator identity (see `/decisions`).
- `POST /api/tasks/{id}/stop` body `{ "reason"?: string }` → `{ task_id, stop_requested: true, reason,
  status }`. `status` is `"stopping"` if a run loop is active (it winds down cooperatively) or
  `"stopped"` if the task was parked at `waiting_approval`/`created` (finalised immediately: open/
  waiting intents are cancelled). Poll the task until `status` is terminal. 404 unknown; **409** if
  already terminal. While stopping, `decide` is refused (409) — approved-but-unstarted actions do not run.

**Decision / stop semantics (G24/G25):**
- **Effect of a denial:** a denied intent is terminal — it never runs; the run resumes and continues
  with the remaining actions. Denial is per intent (or per validated group), never cascading.
- **Expiry:** pending approvals **do not expire on a timer**. One leaves `pending` only when decided or
  when the engine supersedes it (a changed action → new id). So there is no approval deadline to show.
- **Stop time / requester:** the request is captured in the event log as `task.stop_requested` (its
  `ts` is the time; the `reason`/message names the requester when stop came from the dashboard), and the
  task summary carries `stop_requested` + `stop_reason`. Read the stop time from that event.
- **Running actions:** `GET /api/tasks/{id}` carries `running_intents` (count currently executing).

## Management phase (implemented — CLI/GUI parity)

The GUI can do what the terminal does; neither replaces the other. Every write below delegates to the
**same engine store** the matching CLI command uses, so behaviour, validation and safety are identical
on both surfaces. On success the response carries a confirming flag (`created`/`updated`/`added`/
`archived`/`removed`/`repinned`). Errors: `404 {error:"not_found"}` for an unknown engagement;
`409 {error:"conflict", detail:"<engine message>"}` for any engine refusal (duplicate slug, out-of-scope
target, archived engagement, bad value). All writes serialise on the server's shared DB lock.

- `POST /api/engagements` body `{ slug, name?, description?, authorisation_ref?, valid_from?, valid_until? }`
  → `{ slug, name, authorisation_ref, validity, created: true }`. Mirrors `engagement add`. 409 on
  duplicate slug or bad date range; 409 if `slug` is blank.
- `POST /api/engagements/{slug}` body `{ name?, description?, authorisation_ref?, valid_from?,
  valid_until?, max_safety?, clear?: ["valid_from"|"valid_until"|"max_safety"|"authorisation_ref"|"description"] }`
  → `{ slug, name, authorisation_ref, validity, max_safety, updated: true }`. Mirrors `engagement update`.
  The **authorisation reference is set here, exactly as in the terminal** — a normal field, no extra
  gate; the engine's own authorisation/validity checks still govern whether intrusive runs may start.
  - An omitted field (or one sent as `""`/blank) is **left unchanged** — an empty string never
    silently wipes a value. **To blank a field, name it in `clear`** (G28). `max_safety` ∈ `passive |
    active_safe | active_noisy | intrusive`. Dates (`valid_from`, `valid_until`): `YYYY-MM-DD` (a bare
    date = start/end of that UTC day) or full ISO-8601 (e.g. `2026-11-25T16:00:00Z`); a bad date → 409.
    `validity` (read-only, computed) ∈ `active | not_yet_valid | expired | archived`.
- `POST /api/engagements/{slug}/targets` body `{ target, add_to_scope?, resolve?, notes? }` →
  `{ engagement, canonical, kind, in_scope, added: true }`. Mirrors `target add`. **An out-of-scope
  target is refused with 409** unless `add_to_scope: true` (mirrors `target add --scope`, which
  includes exactly that target). `resolve` (default = engine config) controls hostname resolution.
- `POST /api/engagements/{slug}/targets/archive` body `{ target }` → `{ engagement, canonical,
  archived: true, changed }`. Mirrors `target remove` (archive, **reversible**: re-adding the target
  via `POST .../targets` reactivates it — there is no separate "restore" call). Archived targets are
  not listed by the engagement endpoint. Purge (irreversible) is **not** exposed to the GUI; CLI-only.
- `POST /api/engagements/{slug}/targets/repin` body `{ target, ip }` → `{ engagement, canonical,
  address, repinned: true }`. Mirrors `target repin`. `ip` must be a **single plain IP address** (no
  CIDR, no hostname) → 409 otherwise. The target must already exist → 409 otherwise. The address is
  added as an include rule as part of the re-pin; if the re-pin then fails, a rule added here is rolled
  back, so a failed re-pin never widens scope.
- `POST /api/engagements/{slug}/scope` body `{ value, exclude?, note? }` → `{ engagement, value,
  action, added: true }`. Mirrors `scope add` (`exclude: true` → an exclude rule).
- `POST /api/engagements/{slug}/scope/remove` body `{ value, exclude? }` → `{ engagement, value,
  action, removed: true }`. Mirrors `scope remove`.
- `POST /api/engagements/{slug}/scope/check` body `{ value, resolve? }` → `{ engagement, value,
  in_scope, reasons, warnings }`. **Read-only** (makes no change); mirrors `scope check`. Use it to
  preview a decision before adding a target or rule.
- `POST /api/findings/{finding_id}/mark` body `{ classification, note? }` → `{ finding_id,
  classification, effective_classification, marked: true }`. Mirrors `findings mark`. `classification`
  is one of `confirmed_observation | potential_vulnerability | unverified_hypothesis | false_positive
  | requires_manual_validation`, or `"clear"` to drop the analyst override (then
  `effective_classification` falls back to the rule's own classification). The analyst decision is
  kept across re-assessments. `409` on an unknown classification; `404` on an unknown finding.
  - **`note` (G31):** omitting `note`, or sending it as `""`/blank, **keeps** any existing note
    (`COALESCE`, matching the CLI) — it is never silently wiped. `"clear"` drops only the classification
    override; it leaves the note untouched. `finding_id` is **globally unique** (a primary key), so no
    engagement/target appears in the path — the id alone identifies the finding.

## Explicitly NOT in this phase (will 404 / not exist yet)

- Risk plates UI, and the Settings page (the per-job `mode` already carries the auto-run choice).
- Reviewer downloads (buttons absent **and** the server refuses such requests).
- **Report file export** (writing `md`/`html`/`json` report files, as `report TARGET` does). The
  dashboard already *renders* the report model (`/report`) and the compare diff (`/compare`) in the
  browser; emitting downloadable report files is download-adjacent, so it waits on the same owner
  decision as reviewer downloads.
- SSE/WebSocket streaming (the live view polls `/events`).

## Conventions

- Timestamps: ISO-8601 UTC, `null` when absent.
- Unknown-target or unknown-engagement: `404` with `{ "error": "not_found" }`.
- The frontend must tolerate any section being empty (e.g. a target with no findings, no web,
  no services) — the sample covers the populated case; also test the empty case.
- **Request guard (S1/S3).** The server refuses DNS-rebinding and cross-site requests on every route:
  a `Host` header that is not an IP literal or `localhost` → `403`; a present `Origin` that is not this
  same server (its own host+port) → `403`; a POST whose body is not `application/json` → `415`. The
  same-origin app meets all three automatically (relative `/api` paths, `Content-Type: application/json`).
  No CORS headers are ever sent and there is no cross-origin dev mode, so no other site can read a
  response or drive the API. The dev setup reaches the backend through the Vite proxy (same-origin).
