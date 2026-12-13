# Technology and budget: Direction 01

Revision 3. All sizes are **estimates from general knowledge and from the critic's arithmetic, not measurements and not from Lithic**. Measure them in phase 0.

## 1. Dependencies

| Dependency | Why it is needed | Loaded | Estimate, gzipped |
|---|---|---|---|
| React, React DOM | Many small, live, stateful views | Initial | 45 to 60KB |
| Small router, **limit 8KB** | Nine pages, URLs for filters and entries | Initial | 3 to 8KB |
| Lucide icons | Open icon set, imported one by one | Initial | 2 to 4KB |
| React Flow, **or our own small graph** | Pan, zoom, selection, DOM nodes | When the graph opens | 50 to 60KB, or 6 to 15KB |
| Vite, TypeScript, Tailwind | Build, and static CSS from tokens | Build only | 0 JS, 8 to 15KB CSS |

**Own code instead of a library**

| Part | Why | Estimate |
|---|---|---|
| Dialog, popover and menu from the browser, with our own arrow keys | Only one modal dialog, no nested overlays. Approval, Stop and Reveal are inline anyway. | 4 to 10KB |
| One small list routine for log and long tables | Both need the same thing | 2 to 4KB |

**Changed in this revision**

- **Radix is dropped from the plan.** Lithic's `a11y-overlay-focus-management` says to prefer the browser's `dialog` where overlays do not nest, and this product has one modal. The brief asks for Radix where it helps, so this needs to be **confirmed in phase 0** with a test of the dialog, one menu and one tooltip. If Radix stays, add up to 15KB to every row below. The live page would then be near 236KB, above the alarm, and the own graph would be needed.
- **The virtual list library is dropped** for a shared routine of our own.
- This means more code of our own to test. That is the price of the smaller size.

**Left out on purpose:** motion library, component kits, chart libraries, date library, state library, automatic graph layout engines, smooth scrolling, WebGL, syntax highlighting.

**Live regions and dialogs:** a modal dialog makes the rest of the page inert, and live regions with it. Live job and Approval queue therefore have no modal dialog at all.

## 2. JavaScript budget

Routes are split from phase 1. KB, gzipped.

| Part | Low | High |
|---|---|---|
| React, React DOM | 45 | 60 |
| Router | 3 | 8 |
| Own overlay and arrow-key code | 4 | 10 |
| Icons | 2 | 4 |
| Shell and one route, own code | 15 | 30 |
| **Initial route** | **69** | **112** |
| Severity by confidence matrix | 1 | 3 |
| List routine | 2 | 4 |
| **Results, the heaviest read-only route** | **72** | **119** |

| Live job | Low | High |
|---|---|---|
| Initial route | 69 | 112 |
| List routine | 2 | 4 |
| Live job, own code (bay, activity, log) | 15 | 30 |
| Automatic control, sets and groups | 2 | 5 |
| **First usable live view, with the outline** | **88** | **151** |
| Graph, own code (placement, nodes) | 5 | 10 |
| Graph, option A: React Flow | 50 | 60 |
| **Live job with option A** | **143** | **221** |
| Graph, option B: own pan, zoom and drawing, instead of A | 6 | 15 |
| **Live job with option B** | **99** | **176** |

| Limit | Value | Upper estimate |
|---|---|---|
| Initial route | under 150KB (from the brief) | 112 |
| Read-only route with a long list | under 150KB | 119 |
| First usable live view | about 150KB | 151 |
| Live job, **plan** | **225KB or less** | 221 with A, 176 with B |
| Live job, **alarm** | 235KB | Stops further additions until the cause is known |
| Live job, **hard limit** | **250KB** | Never raised again without the owner |

**Order of loading:** the outline first, then the graph. At about 960px the graph is still the default view. Until it has loaded, its place shows the outline, with "Graph is loading". If the operator has already started to use the outline, it stays, and "Show graph" is offered.

**The graph options are compared before the graph is built** (roadmap 2c): the same recorded job, both options, measured by size, long tasks at 300 items, keyboard use and effort. Option A is the main risk to the budget.

## 3. Fonts

| File | Use | Estimate |
|---|---|---|
| Plex Sans 450 | Body, preloaded | 15 to 25KB |
| Plex Sans 600 | Headings, labels | 15 to 25KB |
| Plex Mono 400 | Log, evidence, identifiers, risk level names | 15 to 25KB |
| **Total** | | **45 to 75KB** |

Limits: under 80KB in total, under 60KB before first render (450 and 600: 30 to 50KB). Both hold at the upper estimate.

- Licence: believed to be SIL Open Font License 1.1. **Verify it for the exact version and ship it with the fonts.**
- Subset to Latin, keeping `tnum`, `zero` and `case` where present. Other scripts use system fonts.
- Lithic has no evidence on font size budgets.

## 4. Targets

These are **targets, not measurements**.

| Metric | Target | How to check |
|---|---|---|
| LCP, localhost | under 1.5s | Lighthouse on a production build |
| INP | under 200ms, also during a busy job | Recorded stream at high speed |
| CLS | under 0.05 | Lighthouse, and with live data |
| Graph | no long task over 50ms at 300 items plus their action nodes | Browser profile |
| Group of 20 opens | under 200ms after the server's answer | Browser profile |
| Memory | stable over eight hours | Heap snapshots |

## 5. Offline and live channel

- Everything is bundled. A content security policy allows only the same origin. No reporting to outside services.
- Lithic has **no coverage** of server-sent events, streaming logs or virtual lists. This is general knowledge and our own judgement:
  - One stream per browser, shared between tabs, because browsers allow about six connections per origin over HTTP/1.1.
  - Snapshot, then numbered changes. After a gap or a reconnect, the snapshot is loaded again.
  - A heartbeat, so a quiet job and a dead connection can be told apart. Two missed ones count as late.
  - Graph and log are updated at most four times a second. Requests, stop and connection changes are applied at once.

## 6. Backend contract

**The backend was not examined.** Status:

- **Confirmed** means that the owner has said so. It has not been tested.
- **To be built** means that the owner has said it is missing and will be added.
- Every row without a status is **required, existence unknown**.

The phase says what cannot ship without it. "2" is the single release of live view, approval and Stop.

### Approval

| # | Needed | Phase | Shown if it is missing |
|---|---|---|---|
| C1 | Immutable requests, each with its own ID. **Confirmed:** a changed action is a new instance with a new ID. **Unknown:** the event that retires the old request, links in both directions, the list of changed fields. | 2 | Without the retiring event: no approval. Without links or fields: "This is a new request." |
| C2 | A decision names one request ID. The server refuses it if the request is retired, expired, decided or out of scope, **or if its job is stopping, stopped or finished**. | 2 | No approval in the interface |
| C3 | One request accepts one decision. The first wins, and the second sender is told which. | 2 | No approval in the interface |
| C4 | A decision ID from the client, accepted once, with a lookup that can answer "never received" | 2 | No approval in the interface |
| C5 | Risk level, by one of the five names, and its reason | 2 | Three steps with typing, "Risk not supplied" |
| C6 | Expected effect, exact action, reason, effect of a denial | 2 | "Not supplied by the backend" at that field |
| C7 | Scope decision and rule for **each item** of a request, and for an action without an item | 2 | No Approve control |
| C8 | Expired or unanswered requests never run | 2 | No approval in the interface |
| C9 | An **identity** for whoever reveals or decides, and protection against requests sent from other sites | **1b**, and 2 | No reveal, no approval |
| C10 | **Contract A.** Comparison on true values, a random set ID per job, a mark for sets that look alike, and the limits for each level | 2 | No groups: "To be decided one at a time" |
| C11 | A decision on a set ID and a list of request IDs, judged and answered one by one. A list that is not one set is refused as a whole. | 2 | No groups |
| C12 | Extending the time of an open request | 2 | Time left only. Owner records why the limit is essential. |
| C13 | A short delay before an approved action starts, and a way to cancel it | 3 | "This cannot be taken back" |

### Activity and job control

| # | Needed | Phase | Shown if it is missing |
|---|---|---|---|
| C14 | Action record: ID, kind (approved or automatic), item, decision or rule, who, and status (not started, running, finished, failed, cancelled, interrupted) | 2 | "Outcome not known" |
| C15 | Links from an action to the items and results it produced | 2 | Counts are left out. "Links to items not supplied." |
| C16 | **To be built.** Stop: whether a job can be stopped, the request, the states stopping and stopped, and a lookup. **"Stopped" means that no action is running, none will start, and the server has confirmed both.** | 2 | **No live view and no approval** |
| C17 | **To be built. Contract B.** One numbered order of events for each job, with "stop accepted" as the decisive event. Stop wins over an approval that has not started. Waiting requests are retired. Every approved action ends with a status. | 2 | **No live view and no approval** |
| C18 | Stage states, worker counts | 2 | Left out |
| C19 | Heartbeat, sequence numbers, snapshot | 2 | No live view |
| C20 | Server time | 2 | No time left shown |
| C21 | Log by range, and the full log as text | 2 | Newest part only, and says so |

### Scope, coverage and content

| # | Needed | Phase | Shown if it is missing |
|---|---|---|---|
| C22 | For each item: in scope, excluded, not covered, or undecided, with the rules | 1 | "Scope not decided" |
| C23 | Planned and completed checks for each item, with the reason if one did not run | 1 | "No coverage data" on every count |
| C24 | **Confirmed by the owner: the backend supplies no redaction status, and will not in v1.** Needed instead: report-derived content is served **through the redactor**, and the dashboard's server part knows for each source whether it is. **The dashboard derives the class from the source** (`design-system.md`, section 5). An unknown source counts as raw. To be checked in phase 0: item attributes, names and titles. | 1 | That source is treated as raw and hidden |
| C25 | Raw files are not sent. A neutral label, type, size and time are sent instead. | 1 | Raw files are not listed. The report part of the Evidence page still ships. |
| C26 | Reveal: check the role, write the record, then send the content without allowing it to be cached. No record, no content. | 1b | No reveal control |
| C27 | A list of reveals: who, when, which item | 1b | No reveal control |
| C28 | Search, filters, counts, previews and exports work on content served through the redactor only. Raw files are left out. **Grouping is the one exception** (C10), and gives out only an opaque ID. | 1 | Search and export are off |
| C29 | Roles enforced by the server. A reviewer can never reveal, decide, stop or edit, **and cannot download in the first release**. | 1 | No reviewer access |
| C30 | Scope check, preview and save | 3 | Viewing only |
| C31 | Comparison of two jobs that separates "checked again, not found" from "not checked" | 1b | No Compare |
| C32 | Stable entry numbers for the job record | 1 | Entries are shown without numbers |

### Added in this revision

| # | Needed | Phase | Shown if it is missing |
|---|---|---|---|
| C33 | **Automatic running:** read and change the engagement ceiling and the job's setting, the value that applies, and enforcement when each step starts. Off for every new job. Never intrusive, destructive or unknown. Never releases a waiting request. Every change is recorded. | 2 | "Automatic: off", fixed, if the server confirms that nothing runs without a decision. Otherwise phase 2 does not ship. |
| C34 | **Contract C:** "Continue" recorded after a reveal, and checked at the approval | 2 | Requests with hidden content can only be denied |
| C35 | Severity and confidence for each result, by the owner's names | 1 | "Not recognised" or "Not supplied" |
| C36 | Facts for group members: new item, earlier failure on the same item | 2 | Left out. The line above the list says that these facts are not supplied. |

**The browser is not a safety control.** The steps in the interface prevent slips. C1, C2, C7 to C11, C16, C17, C25, C26, C29, C33 and C34 are what make the product safe.

## 7. Browser support

Assumed: current Chrome, Edge, Firefox and Safari on a desktop. To be confirmed by the owner. The plan now depends on the browser's own dialog and popover, so old versions would change it.
