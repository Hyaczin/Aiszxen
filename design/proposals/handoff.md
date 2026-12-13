# Handoff: creative-director · Aiszxen Engagement Dashboard, DESIGN revision 3 · 2026-12-12

- **Status:** APPROVED for phases 0 and 1 only. REVIEW_REQUIRED for the live and approval phase.
- **Objective:** make edits E1 to E19 from `critique-r2.md` on the basis of the owner's decisions, round 2
- **Confidence:** medium. High on consistency of the rules. Low on reading behaviour in groups, graph placement, sizes and key presses, which are estimates or untested.

Design only. No implementation code.

**Revision 3.1, after the owner's approval (edited by the main session, not by the creative-director).** Phases 0 and 1 are approved. The live and approval phase is **not** approved. Changes: the redaction status is derived by the dashboard from the source, because the backend supplies none (`design-system.md` 5, `pages.md` 7, C24, C25, C28). "New engagement" is gone from the read-only Overview. Reviewer downloads are off. Native dialogs are on trial and can be reversed after screen-reader testing.

## Order of building, as the owner asked

1. **The read-only phase is intended to be built first.** The owner has approved it. The conditions below still apply.
2. **The live and approval phase is not ready to be built.** Its rework of grouped review needs **one more critic pass** that confirms it. Stop must also exist in the backend.
3. Live view, approval and Stop are released **together or not at all**.

**Before the read-only phase can start**
- Done: the owner has approved phases 0 and 1.
- Phase 0 is accepted (`roadmap.md`). In particular, C22 to C25, C28, C29 and C35 have an answer from the backend.
- Done: the contrast script has passed, and the token file parses.
- For 1b also: an identity for whoever reveals (C9), C26, C27, C31.

## Files created or changed

In `D:\Aiszxen\design\proposals\`: `direction-01.md`, `design-system.md`, `design-tokens.json`, `pages.md`, `motion-spec.md`, `tech-and-budget.md`, `roadmap.md`, `traceability.md`, `handoff.md`.

Not changed, as instructed: `decision.md`, `critique.md`, `critique-r2.md`, both `handoff-critic` files, `comparison.md`, `direction-02.md`, `direction-03.md`. The last three still describe the first version. `direction-01.md` replaces them.

## Resolution table

"Specified" means written down. Nothing has been built or tested.

### Edits E1 to E19

| # | Status | Where |
|---|---|---|
| E1 Matrix, confidence everywhere | Specified | `pages.md` 1, 2, 6, 8; `design-system.md` 8 |
| E2 Confidence labelled, no mark | Specified | `design-system.md` 4.7 |
| E3 Five severity names | Specified. Token names `sev-1` to `sev-5` kept, with a written mapping. | `design-system.md` 2, 4.1; tokens, `mapping`; `pages.md` 1 |
| E4 C28, C29 in phase 0, identity before 1b | Specified | `roadmap.md` 0, 1b; C9 |
| E5 Neutral rule in the document | Specified | `direction-01.md` 5; `design-system.md` 8; tokens |
| E6 Steps and groups by name | Specified | `direction-01.md` 8.4; tokens, `mapping` |
| E7 Group flow | Specified. **Needs the critic pass.** | `direction-01.md` 8.5; `design-system.md` 8; `pages.md` 5 |
| E8 Risk plate | Specified. Greyscale test in phase 0. | `design-system.md` 4.7 |
| E9 Automatic running | Specified | `direction-01.md` 8.11; `pages.md` 4, 9; C33 |
| E10 Default texts | Specified | `design-system.md` 8; `pages.md` 4; `direction-01.md` 8.9 |
| E11 Stop as a condition, "Stopped" defined | Specified | S19; `pages.md` 4; C16; roadmap 2 |
| E12 Server refuses approvals during a stop | Specified | Contract B; C2, C17 |
| E13 Focus for Stop | Specified | `direction-01.md` 8.6 |
| E14 One reserved band, heights | Specified | `pages.md` 4 |
| E15 Continue by hand after a reveal | Specified | Contract C; S17; C34 |
| E16 Identity on original values | Specified | Contract A; C10, C11 |
| E17 `Shift+A` and unseen facts | Specified | S6; `direction-01.md` 8.3, 8.7 |
| E18 Size plan, graph comparison | Specified. **The comparison itself is work for 2c.** | `tech-and-budget.md` 2; roadmap 2c |
| E19 Remaining points | Specified | See n3, n4, n6, n9, n10, n11, M9 |

### Findings R, M and n

| # | Status | Where |
|---|---|---|
| R1 Steps and groups | Specified, as the owner decided | 8.4 |
| R2 Grouped review by keyboard | Specified: about 12 or 13 key presses instead of about 49 (estimate) | 8.5; `pages.md` 5 |
| R3 Risk looks like severity | Specified | `design-system.md` 4.7 |
| R4 Automatic running | Specified, with a ceiling added | 8.11 |
| R5 Release rule for Stop | Specified. The exception for approval without Stop is deleted. | S19; roadmap 2 |
| R6 Matrix | Specified | `pages.md` 6 |
| M1 Approve on a timer after a reveal | Specified | Contract C |
| M2 Requests that only look identical | Specified | Contract A |
| M3 Server refuses during a stop | Specified | Contract B |
| M4 Focus for Stop | Specified | 8.6 |
| M5 Space for Stop and connection | Specified | `pages.md` 4, "The band" |
| M6 `Shift+A` | Specified | S6 |
| M7 Default texts | Specified | As E10. The lane is filled in order of arrival. |
| M8 Gaps in the group flow | Specified. Denying a group is confirmed too. | 8.5, 8.7 |
| M9 Graph at 960px | Specified. The graph stays the default, as the owner decided. | `pages.md` 4 |
| n1 Severity token names | Solved by a mapping, not by renaming | Tokens, `mapping` |
| n2 Five columns | Specified | `pages.md` 1 |
| n3 What is still unknown about new IDs | Specified | C1; `direction-01.md` 17 |
| n4 Deny during a stop | Specified: stays until the server has accepted the stop | S16, 8.9 |
| n5 Rule in the document | Specified | As E5 |
| n6 Widths of the queue page | Specified | `direction-01.md` 5; tokens |
| n7 C28, C29 | Specified | roadmap 0 |
| n8 Identity for reveal | Specified | C9; roadmap 1b |
| n9 S8 as a time rule | Specified | S8 |
| n10 Several items or none | Specified. Such requests are never grouped. | 8.3, 8.4, 8.5, S13 |
| n11 Rust bar on every action | Accepted, and asked in the greyscale test | `design-system.md` 4.8; roadmap 0 |

### Earlier items that were open

| # | Status |
|---|---|
| B6 Stop | Specified now in full: contract B, focus, band, release rule |
| S-1 Volume | Grouped review reworked. **The real volumes are still unknown.** |
| S-5 Sound | Deferred. Lithic has no coverage, and the notification with a count comes first. |
| S-6 Small widths | Specified, with one stated limit: below 484px height the three panes are not visible together |
| S-7 Graph placement | Rule specified. Proof on recorded data in 2c. |
| S-9 Severity against other marks | Risk now has its own form. Test in phase 0. |
| S-12 Greyscale | Test in phase 0 |
| S-14 Budgets | Plan of 225KB, upper estimate 221KB with React Flow |
| N3, N11 "Deny several" | Phase 3 |
| All other B, S and N items | Closed in revision 2, confirmed by `critique-r2.md` |

## Key findings

- **The three safety contracts can be tested against the server alone** (`direction-01.md` 8.12).
- **Every timer was checked** (8.13). Three of them could bring Approve back: after a reveal, after a reconnect, and after a refused stop. None can now.
- **New tokens:** `risk-edge`, `risk-text`. No existing colour value changed.
- **Sizes, upper estimates:** initial route 112KB, read-only route 119KB, live page 221KB with React Flow or 176KB with our own graph.

## Interpretations and additions, for the owner to check

1. The word "Risk" stands **inside** the plate, next to the number. The critic had proposed a number alone.
2. "By set" is the default view of the queue. The critic had it on request.
3. Denying a group takes two steps, like approving.
4. Requests with several items, no item, or an item name with a removed value are never grouped.
5. The engagement ceiling starts at off. Lowering it lowers running jobs, and raising it raises none.
6. Running jobs in the read-only phase are shown as a still copy that says it is not live and cannot stop the job. This is our reading of "no live watching".
7. If a single job cannot be stopped, it has no live view either.
8. Radix is replaced by the browser's own dialog and popover, to be confirmed in phase 0. The brief asks for Radix where it helps. If it stays, the live page comes to about 236KB with React Flow, above the alarm.
9. After a reconnect or a refused stop, "Continue with this request" is needed. This is stricter than was asked.

## Evidence (what was actually read or run)

**Read boundary, set by the owner:** in `D:\Aiszxen`, only `design\proposals\` was read. **No statement here describes what the backend can do,** apart from what the owner wrote in `decision.md`.

**Read for this revision:** `decision.md` and `critique-r2.md` in full, the eight spec files that were revised, the start of the old handoff, a text search of `knowledge/` for native dialogs, and parts of two Lithic notes (`a11y-overlay-focus-management`, `compare-overlay-primitives`).

**Run:** nothing. The new contrast rows repeat values that were verified for other tokens. The JSON was read through and not parsed by a tool.

## Limitations / not covered

- Key presses, heights and sizes are arithmetic on paper.
- No browser, screen reader, real data or logo was available.
- "Go to decision" makes it possible to approve without reading. The confirmation says how many members have not been on screen, and does not block. The reading test decides if that is enough.
- Telling look-alike sets apart reveals that hidden values differ. This is accepted in contract A.

## Open questions for the user

1. How many requests does a typical and a large job produce, and how many of them are identical?
2. What is the pass mark for the reading test, and do members start included? Proposal: grouped review misses no more planted requests than single review.
3. Can the backend compare true values and give out a set ID? Without this there are no groups.
4. Do requests expire, can the time be extended, and what does a denial do to the job?
5. Can an approved action be delayed briefly, so it can be taken back?
6. Answered: reviewer downloads are off in the first release.
7. May the engagement ceiling be changed in this interface, or is it set elsewhere?
8. Do scope changes affect a running job?
9. Should a reveal need a reason? Who reads the list of reveals, and how long is it kept?
10. Does the backend have its own descriptions of the five risk levels?
11. **For the live phase:** can the log be streamed through the redactor? If not, the whole live log is raw and hidden by default.
12. **For the live phase:** the automatic-running control sits in Scope and settings, which is planned for phase 3, but release 2 needs it.

## Recommended next step

1. Run the contrast script and parse the token file.
2. Done: the owner approved phases 0 and 1. Phase 0 comes next.
3. `design-critic`, as a separate agent, checks grouped review (8.5, `pages.md` 5) and contracts A to C **before the live and approval phase is built**.

## Contract gaps (2026-12-12)

From comparing `dashboard/contract/API-CONTRACT.md` and its two samples with the approved spec. **Nothing here is invented in the interface.** Until a gap is closed, the build does what the last column says.

### Settle first

| # | Gap | Until then |
|---|---|---|
| G1 | **Raw file names appear in findings.** `findings[].evidence[].files` holds a file path, but the redaction model says raw files are listed by kind and count because a name may contain a secret. Should the server drop `files`, or send a count? | The name is never displayed. "‹n› raw files from ‹run›". **The name still reaches the browser.** |
| G2 | **A target has no `checked` value** in the engagement detail. Only ports do. Without it, the states "in scope, checked" and "in scope, not yet checked" cannot be shown for targets. | "In scope. No coverage data." |
| G3 | `report.scope.decision` is a boolean, `in_scope`. How does it say **undecided**? Which rule decided? | Only `true` is in scope and only `false` is out of scope. Anything else is undecided. No rule is named. |
| G4 | **What does `scales.matrix` count:** open findings only, or also not reproduced, hypotheses and false positives? The filtered list must match it. | Compared with the list. A difference is stated on the page. |
| G5 | What does `coverage.open` mean? In the sample it is 2, while `not_run` is 3. | `not_run` is shown. `open` is not. |

### Fields the spec uses and the contract does not have

| # | Missing | Until then |
|---|---|---|
| G6 | Overview: confidence of the top results, items checked, job state | Left out |
| G7 | Engagement: confidence for each severity, include and exclude rules, partly checked items | Left out. Rules are shown for each target. |
| G8 | Raw files: size, time, run | Kind and count only |
| G9 | `evidence.from_report`: which finding it belongs to | One list for the target |
| G10 | Who is looking: operator or reviewer | No reviewer mode. Everyone sees Reports in the document layout. No download buttons at all. |
| G11 | Report download for the operator (Markdown, HTML, JSON) | No download |
| G12 | Past decisions | No decision margin in the document |
| G13 | Shapes of `hosts`, `enumeration.entries`, `limitations.entries`, `false_positives`, `not_reproduced`, `stale_warning` and `summary.changes`. `hosts` is in the contract and not in the sample, the others are empty. | A count and "Details are not described in the contract" |
| G14 | All values of coverage `verdict`, run `status`, target `status`, and evidence `kind` | Unknown values are shown as received |

### In the samples

- There is no detail for `acme-webapp`, and a report only for `10.10.11.42`. The sample server answers with an error that says so. It does not make up data.
- The coverage summary adds up to 11, but only 3 rows are listed. Is the list shortened for the sample, or can it be incomplete?
- Port 445 has a finding (F-0002), but `checked` is false and `smb.enum` is `not_run`. Can a finding exist on something that was not checked?
- `meta.redactions` is 2, but `[REDACTED]` does not appear. A sample with a masked value would let us test that display.
- The app logo was not supplied. A text name is used.

## Contract gaps found while building (2026-12-13)

From building the read-only phase and comparing the samples with a real, never-run report. Nothing is invented in the interface.

| # | Gap | What the build does |
|---|---|---|
| G15 | `scope.at_execution` and `scope.changed_since` are booleans in the sample and **lists** in the backend's answer. The contract describes neither. | `changed_since`: `true` or a list with entries means changed. `at_execution` is not shown. |
| G16 | The overview sample has no `checked_targets`, although the contract does (G6). | "No coverage data", and empty cells instead of zeros |
| G17 | The report has no `checked` for the target itself, only the engagement detail has. | The contract's definition is applied to `target.runs`: any run with status `completed` |
| G18 | The backend also sends fields the contract does not describe, among them `web.screenshots`, `web.technologies`, `scope.decision.reasons`, `target.notes` and `engagement.rules_of_engagement`. **Can `web.screenshots` contain file names?** If so, they reach the browser. | Not shown |
| G19 | In the sample, `udp/161` is `undecided` on a target that is `in_scope`, but the contract says a port inherits the target's scope. | Shown as received |

**G15 to G20 are resolved** in the contract (commits 7002707 and 3b36a2b), and the read-only pages follow it.

## Live view: built 2026-12-13, not released

The owner approved building it on 2026-12-13, including starting jobs, approving and Stop. Built against commit 64c8248 and tested against a stand-in backend only (`dashboard/dev/sample-live.ts`). **No real job has been watched, decided or stopped with it.** The release gate in `roadmap.md` still applies, and the extra critic pass on grouped review has not been done.

**G21 to G25 are resolved** in the contract (commit 35bd0e9), and the live view follows it:

- **G21:** `members[].scope` is the scope of the action's own target. Approve needs `in_scope`. The interface no longer compares hosts itself.
- **G22:** a group may hold targets with different scope. It is shown as one. Members that are not in scope are listed but are never part of the group's decision, and can be denied one at a time.
- **G23:** "Start a job" shows what each mode runs without asking, from `/api/policy`.
- **G24, G25:** `effect`, `running_intents` and the time of the stop are shown. Requests do not expire.

- **G26** (commit 64c8248): `GET /api/policy` with the default configuration looked as if `auto` ran every level. The engine holds intrusive and destructive back in every mode. The policy now says so in `always_gated_risks`, and the interface takes that floor into account. The build session ran the backend's test for it on a clean copy of the commit: it passes. If a server reports no floor, "Start a job" does not offer a mode that would run those levels.

Not seen by the build session: G21 working on a real job. It should be part of the first supervised run, with an action aimed at a host outside the scope.

Not built, or different from the spec: `Shift+A` and the other letter shortcuts, group nodes and "Tidy layout" in the graph, the filter for actions, Maximise, the separate Approval queue page for several jobs, and reveal (phase 1b). Deny is also off while the answer to a stop is open.

## Management forms, console, classifying, runs, compare and report files: built 2026-12-13, not released

Built from `dashboard/BUILD-BRIEF-PHASE-2.md` against commit a1038ea. The brief came through another session. It says that "New engagement" is approved again, which reverses round 3 in `decision.md`. Classifying results, past runs, comparing runs and the place of the report files came the same way, as the owner's decision. The owner confirmed both in the build session on 2026-12-13, after they were built (`decision.md`, round 5).

The forms were run in a browser against the real backend with invented data. **The console has only run against the stand-in**, because no real job has been started.

Found while building, by trying the real server:

| # | Finding | State |
|---|---|---|
| S1 | Any website open in the operator's browser could change scope, and reach the job endpoints. | Fixed in f0ac9b1, checked: 403 and 415 |
| S2 | A failed re-pin left its address, range or name in the scope. | Fixed for the dashboard in f0ac9b1 and for the command line in e6210fa, both checked |
| S3 | `--dev-cors` let every website read and change the data. | Fixed in a1038ea, checked: the option is gone, and another origin gets 403 |
| G27, G28 | Scope rules and stored values were missing from the engagement. | Resolved, used |
| B1, B2 | The suggested report command named no engagement. Compare answered 500 for an unknown run. | Fixed in 21dd814, checked |
| G30 to G34 | Shape of compare, notes, states, report files | Resolved, used |
| G35 | `units` of a run that only wrote a report holds other counts, not states | Resolved in aaca6f0, used |
| G29 | Allowed values, date format and how to restore a target | Resolved |

Decided while building:

- The console shares the log's place, behind a switch, so that the approval bay, graph and log stay visible together at 960px (condition 8). The log is shown first.
- Every refusal has status 409. After a refused target, the read-only scope check is asked if scope is the reason. Only then is "Add this target to the scope" offered.
- A value that contains `[REDACTED]` is never sent back, because it would overwrite the real one.
- Results is no longer read-only: a result can be classified. The outcome is said where the result is after the change, and the focus follows it.
- Compare shows only fields that the contract names. A part that was not compared shows the reason, never "no difference".
- The place of the report files is shown with its full path, which can contain the name of the user or the client. Nothing is written or downloaded from the browser.
- Removing a rule, archiving and re-pinning ask first. A new rule has neither "include" nor "exclude" chosen.
