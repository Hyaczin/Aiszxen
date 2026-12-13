# Roadmap: Direction 01

Revision 3.1. The owner has chosen Direction 01. **Phases 0 and 1 are approved. The live and approval phase is not.** Phases have no dates, because the brief gives no effort budget. C numbers refer to `tech-and-budget.md`, section 6. S numbers and contracts A to C refer to `direction-01.md`, section 8.

## Releases at a glance

| Release | Contains | Needs before it is built |
|---|---|---|
| **1** | Read-only dashboard | Approved. Phase 0 |
| **1b** | Reveal, compare | Identity (C9), C26, C27, C31 |
| **2** | **Live view, approval and Stop, together or not at all** | Stop in the backend, and **one more critic pass on grouped review** |
| **3** | Start a job, edit scope, settings | Release 2 |

**There is no release that shows a job live without Stop and approval.** The read-only phase is built first.

## Phase 0: Foundations

**Work:** go through the backend contract and mark each row as existing, missing or partial. Tokens, fonts, both layouts, themes. Checks for size, contrast and offline use. Fixture data that is clearly marked.

**Accepted when**
- Every C row has an answer. **C22 to C25, C28, C29 and C35 are settled before phase 1 starts. C9, C26 and C27 before 1b.** C1 to C4, C8, C10, C11, C16, C17, C33 and C34 have a plan.
- A script checks every colour against every surface in both themes.
- Severity, risk, waiting and the scope states are told apart in greyscale by people who have not seen the design. They are asked what "Risk 3" and the gauge mean. "Find the highest severity" is timed.
- A greyscale screenshot of the live job still shows the line and its two sides, also when every action carries the rust bar.
- Real strings have been rendered in both faces, including the five risk names.
- The browser's own dialog, menu and tooltip have been tried with a keyboard and a screen reader, and the choice against Radix is confirmed or reversed.
- React Flow has been measured alone.
- The app loads with the network off. Font licences are in the repository.
- The owner has named the expected number of approvals per job, and how many are identical.

## Phase 1: Read-only dashboard

**Pages:** Overview, Engagement (no start), Item detail, Results, Evidence, Reports (reading and download), Scope (viewing). The reviewer's document mode.

There is no Hold column in this phase and no live channel. **Pages never refresh themselves.** Past decisions appear in the document's margin if the backend has them. The margin has a neutral rule, so the hold line is not visible yet.

**Accepted when**
- Every count can be traced to a backend value, and item counts add up.
- The severity by confidence matrix adds up to the list, filters it, and works at 320px and with the keyboard.
- Confidence never appears without its label or column head.
- All five severities are on Overview, critical first.
- An out-of-scope item never appears as "not yet checked", on any page, in any export. An item without a decision says so.
- Without coverage data, every count says "No coverage data".
- Job states say "As of ‹time›". A job that was still running says that the page is not live and cannot stop it.
- **Raw content is not in any network response,** page source, search count, file name or export. Tested at the network level, with marked test values planted in raw files of every type.
- A source that the dashboard does not know is treated as raw. Tested with an invented source.
- **The Evidence page is never blank:** every result shows its report-derived content, with and without raw files.
- No text claims that masked content is free of secrets.
- The Overview has no "New engagement" button.
- A reviewer's request to download is refused by the server, and the buttons are absent.
- Copy and the operator's downloads contain the masked text, never an original value that the redactor replaced.
- All pages work with the keyboard alone, at 320px, and at 200% and 400% zoom.
- Initial route JS is under 150KB gzipped, measured. The plan is about 112KB.

### 1b. Reveal and compare

**Work:** reveal with its record, list of reveals, comparison of two jobs.

**Accepted when**
- A reveal carries the identity of the person (C9).
- A reveal sends content only after the record is written. If writing fails, nothing is sent.
- A reviewer's request to reveal is refused by the server, tested without the interface. The control is not in the reviewer's page.
- Revealed content is gone after "Hide now", leaving, reloading and the idle time, and is not in browser storage or cache.
- Reports still withhold a raw file after it was revealed.
- Reveal works with the keyboard and a screen reader.
- Compare separates "Checked again, not found" from "Not checked", and shows changes of severity and confidence.

## Phase 2: Live view, approval and Stop

**One release.** 2a, 2b and 2c are **build steps, not releases**. They run only against recorded data or a test backend. No one uses them on a real job until the release gate is passed.

### Before any build step starts

1. The owner has approved the live and approval phase.
2. **One more critic pass has checked the grouped-review flow** (`direction-01.md` 8.5, `pages.md` 5), and its findings are resolved.
3. Stop exists in the backend (C16, C17), at least in a test version.
4. Contracts A, B and C pass their tests **against the server alone**.
5. The pass mark for the reading test is set.

### 2a. Build step: watch

**Work:** live channel, band, stages, outline, activity stream, log. The outline comes before the graph, so the accessible route is the first route.

**Done when**
- After a minute without connection, the page ends up the same as a fresh load. Approve does not come back without the operator.
- The band never changes its height, with every text at 900, 960 and 1024px.
- Automatic steps, if enabled, are all in Activity with the level that allowed them, including failed ones.
- A recorded busy job plays at four times its speed with INP under 200ms.
- Log, activity and outline do not move while someone reads them. No log line is announced.

### 2b. Build step: decide and stop

**Work:** queue by set, bay, steps by risk level, frozen groups, automatic running, Stop, all failure states.

**Done when, approval**
- **Accident test, automated:** requests arrive, are replaced and expire at every moment of a press. Included: repeated keys, double click, double tap on Deny, clicks without a press, a press long after a replacement, and replies that arrive after the operator has moved on. No unintended decision in any case.
- **Approve never comes back by itself.** Tested by waiting after a replacement, a reveal, a reconnect, a refused stop and a changed group.
- Two windows with opposite decisions: the first wins, and the second says so.
- A lost reply shows "Not confirmed" and ends in a recorded result or "Not received". No decision is sent twice.
- Focus moves at the press, never at the reply, and never falls to the page body.
- Each of the five levels, and missing or unknown risk, has the steps of 8.4. One item without a scope decision, or hidden content, means no Approve.
- `Shift+A` approves nothing while part of the request has not been in view.
- The whole flow works with NVDA and one other screen reader, in reading mode and without letter shortcuts.
- Every approved action lands in Activity and in the outline, and its outcome is shown, including failure and "Nothing new found".

**Done when, groups**
- **Contract A** passes all seven tests of 8.12 against the server.
- Requests that arrive after opening never join. A replaced member leaves, and Approve stays off until the operator reviews the rest.
- Changing "Include" closes an open confirmation.
- All 20 members are on the page at 960 by 600, one line each, and each can be unfolded.
- A set of 20 and a set of 10 at active_noisy are approved with no more than 15 key presses, counted on the real page.
- The server's answers are shown for each member, including a mixed result.
- **Reading test:** 30 requests in a row with planted wrong ones, single and grouped, with members included at the start and not included at the start. **Proposed pass mark, for the owner to set:** grouped review misses no more planted requests than single review. If it fails, groups do not ship in that form.

**Done when, stop**
- **Contract B** passes all six tests of 8.12 against the server.
- "Stopped" appears only after the server has confirmed that nothing runs and nothing will start.
- Stop has been tested while connected, while disconnected, with a lost reply, when refused, from a second window, and when the job finishes first.
- Focus follows the table in 8.6. It never falls to the page body.
- Nothing in the bay moves when the controls give way to the status line.

**Done when, automatic running**
- Every new job starts at off, whatever the job before it had.
- The server refuses a job setting above the ceiling, and any setting for intrusive, destructive or unknown. Tested without the interface.
- The ceiling is lowered during a job: no new step above it starts, steps not started wait, running steps are reported, and no waiting request is released. Raising it changes no job.

**Done when, layout**
- At 960 by 900, 960 by 600 and 960 by 484, bay, graph or outline, and log are visible together, with at least six log lines. The same while disconnected, confirming a stop, stopping, and with a group open.
- `o` and `m` switch between outline and graph. The visible switch does the same.
- The page has been tried at 1280 by 720, 1024, 900, 768 and 320, and at 200% and 400% zoom.

### 2c. Build step: graph

**Work:** first the placement rule on recorded data, then the comparison of React Flow with a small graph of our own, then the graph.

**Done when**
- The rule was proven on recorded data with at least four levels and 300 items, before the graph was built.
- **Both graph options were compared on the same recorded job,** by size, long tasks, keyboard use and effort, and the choice is written down.
- No placed node moves and no group changes unless the operator asks.
- Action nodes are never counted as items, and people who have not seen the design can tell the two apart.
- 200 automatic steps on one item add one node.
- A group shows its highest severity, waiting requests and out-of-scope items.
- Scope and waiting marks are visible at every zoom.
- No long task over 50ms at 300 items plus action nodes.
- Every fact in the graph is also in the outline.

### Release gate for phase 2

**All of it, or nothing is released:**
- 2a, 2b and 2c are done.
- Contracts A, B and C pass against the **real** backend.
- A job that cannot be stopped shows neither a live view nor an Approve control.
- The live page is at 225KB or less. Above 235KB the cause is found first. 250KB is never exceeded.
- The owner has tried it and released it.

## Phase 3: Control

**Work:** start a job, edit scope, settings, "Deny several". "Take back", if the backend supports it.

**Accepted when**
- The scope preview matches the backend's decision on a shared set of cases.
- Removing an exclusion always asks for its own confirmation.
- "Start a job" shows automatic running at "Off".

Until then, jobs are started the way they are today. The server starts each of them with automatic running off.

## Phase 4: Long use

**Work:** eight-hour job, tuning of settle time (400 to 1,000ms), group size (never above the limits of 8.4 without the owner) and thresholds, accessibility review.

**Accepted when**
- Memory is stable over eight hours.
- The operator has used it for real jobs, and a retro records what slowed them down.

## Order of risk

1. Contracts A, B and C. Without them the safety promises are empty.
2. C22 to C26, C28 and C29 for the read-only release.
3. The accident test. Write it before the bay.
4. The reading test for groups.
5. Placement in the graph.
