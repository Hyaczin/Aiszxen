# Direction 01: Hold Line

**Chosen by the owner on 2026-12-12** (`decision.md`). Revision 3, after `critique-r2.md` and the owner's second round of decisions. Not approved for implementation.

**One idea:** a vertical line runs through the product. Left of it is the record: what was found, what has run, what was decided. Right of it is what is proposed and held. Nothing consequential crosses the line unless the operator lets it.

**One product, two reading modes**

| Mode | Who | Character |
|---|---|---|
| **Cockpit** | The operator | Dense, live, fixed places for decisions |
| **Document** | Reviewers on every page, and everyone on Reports | Quiet, numbered, one column, read from top to bottom |

The document mode takes its **layout** from `direction-02.md`, The Register, as the owner decided. Section 5 lists what was taken and what was not.

**Section 8 is the only home of the approval rules.** Other files refer to it and do not restate it. `comparison.md`, `direction-02.md` and `direction-03.md` are kept as the record of the choice. Where they describe S3, S4 or S5, this file replaces them.

## 1. Concept

Industrial interlocks make "held" a visible physical state. Hold Line does this for a job.

- **Record** (left): the graph or outline, the **activity stream**, the log, results, evidence.
- **Hold** (right): requests waiting, and the request or group being read.
- **The line**: 2px, brand rust. It carries marks. Each waiting request has an amber mark on its right side. Each approved action has a rust mark on its left side, at its entry in the activity stream.

When the server records an approval, the summary crosses the line and lands in two places on the record side: an entry in the activity stream, and an action node beside its item in the graph. A denied request does not cross. It is listed under "Decided" in the Hold column.

**By default the operator decides every action.** If the operator turns on automatic running for a job (8.11), those steps never touch the Hold column. They appear directly in the stream and the graph, marked "Automatic".

**Where the Hold column is open:** Live job and Approval queue. On the other cockpit pages it is a 56px rail with the waiting count, at the same edge, which the operator can open. Reviewers have no Hold column, because they decide nothing. The operator keeps the rail on Reports.

## 2. Rationale

- The approval boundary is the composition of the product, not a dialog on top of it.
- A fixed place for decisions protects against accidents. Content can arrive without changing the place where decisions are made.
- A finished job is the record without the Hold column, which is why a document suits the reviewer.

**Test of the idea:** in a greyscale screenshot, the line, its marks and the two sides must still be understood. If not, the line is decoration and must be reworked. By default every action has been approved, so the rust mark is on all of them. The test must also ask whether the mark still says anything then (n11).

## 3. Palette

Warm graphite (dark, default) and warm off-white (light). Each colour has one job.

| Role | Used only for |
|---|---|
| Rust | The line, things that have crossed it, the logo, and the fill of ordinary primary buttons |
| Amber | A small mark meaning "waiting for you" |
| Steel blue | Links, selection, focus ring |
| Cyan | Running or live now |
| Rose ramp | Severity of results |

**Severity is the only filled block of colour in lists, tables and the graph.** Waiting is a small amber square with plain text. Risk is a neutral outlined plate that contains the word "Risk". Confidence has no mark. Failed, stopped and disconnected states have no hue and no filled block.

**`#8c4f33` on dark** reaches only 2.92:1 at best, so it is a fill there. The lifted `#d18a67` draws lines and text.

Values and ratios are in `design-system.md`.

## 4. Type system

IBM Plex, self-hosted: **Plex Sans** 450 and 600, **Plex Mono** 400.

Figures are tabular by default according to Lithic's spec table. Choosing 450 over 400 for small text on dark is our own judgement, to be tested with real strings.

Scale: 12 / 13 / 14 (cockpit base) / 16 (document base) / 20 / 28.

## 5. Layout and grid

### Cockpit

Live job:

| Width | Nav | Hold | Record |
|---|---|---|---|
| 1440 | 176 | 384 | 878 |
| 1280 | 56 | 384 | 838 |
| 1024 | 56 | 336 | 630 |
| 960 | Menu button in the header | 320 | 638 |

Approval queue, where Hold contains a list and a wider bay:

| Width | Nav | Record | List | Bay |
|---|---|---|---|---|
| 1440 | 176 | 300 | 340 | 622 |
| 1280 | 56 | 240 | 340 | 642 |
| 1024 | 56 | Newest entry, above | 320 | 646 |
| 960 | Menu | Newest entry, above | 320 | 638 |
| 768 | Menu | Newest entry, above | 320 | 446 |

The line takes 2px of each row. **From 900px wide and 484px high, the bay, the graph and the log are visible together.** Heights and the collapse order are in `pages.md`, page 4. Live job is a fixed-height workbench. All other pages scroll.

### Document

| Taken from 02 | Not taken |
|---|---|
| One reading column, up to 72 characters | Literata and the cool palette: one product keeps one type family and one set of colours |
| Numbered entries with hanging numbers | Signing entries: reviewers decide nothing |
| A margin at the end for decisions | Printed plates instead of a live graph |
| A contents list made from the record | The command line |
| Page scroll, no panes, a stable link for each entry | |

**The rule between text and decision margin is neutral, 1px, `border-control`.** It is not the hold line. In the document everything is already decided, so nothing is held on its right side. The rust line therefore keeps one meaning, and the operator never sees two of them on Reports.

## 6. Navigation

Engagement list, then a nav inside an engagement: Summary, Items, Live job, Waiting (count), Results, Reports, Scope and settings. Reviewers see: Summary, Items, Job records, Decisions, Results, Reports, Scope.

| Key | Does |
|---|---|
| `q` | To the waiting list |
| `m` | Show the graph and move focus to it |
| **`o`** | **Show the outline and move focus to it** |
| `l` | To the log |
| `f` | Maximise the current pane |
| `/`, `?` | Find, help |
| `Shift+A`, `Shift+D` | Approve, deny. Only inside the bay (S6). |

**Check of `o` against the rules:** it is not used elsewhere in the app. It changes a view and decides nothing. It is ignored in text fields. Like every letter key, it can be switched off or reassigned (WCAG 2.1.4). Screen readers use many letters themselves in reading mode, so `o` may not reach the page there. The visible "Graph | Outline" switch in the pane head does the same and is reached with `Tab`. No function depends on a shortcut. Landmarks, headings and `Tab` are the main route.

## 7. Hero concept

There is no hero. The first impression is the live job: a calm record on the left, the line, and on the right either "Nothing is waiting for you" or one request, laid out to be read.

## 8. Approval model (authoritative)

### 8.1 Queue and bay

- **Queue:** compact rows, shown **by set** or **each request**. A row opens a request or a set. A row can never approve or deny.
- **Bay:** a fixed region that shows one request, or one frozen group, in full. Decision controls exist only here.
- The bay starts empty, and **only the operator fills it**.

### 8.2 Rules

| # | Rule |
|---|---|
| S1 | Arrivals never take focus, never open, and never change the bay. |
| S2 | New requests and sets go to the end of the queue. The order never changes by itself, and a row never changes its kind by itself. A set's count may rise in place. |
| S3 | **A request is immutable and has its own ID.** If anything in it changes (action, item, parameters, risk, scope decision, reason), the old request is retired and a new one with a new ID joins the end of the queue. Approve is never available again on a retired request. The new one must be opened by the operator. |
| S4 | **Settle time.** A newly shown Approve ignores presses for 800ms, and Deny for 300ms. This applies after opening, after "Continue with this request" and to every confirmation. "Confirm stop" uses 300ms. It guards **only** against a press that was already on its way. It never brings Approve back (S17). |
| S5 | **Activation is a normal click event** on a native button, from mouse, touch, `Enter`, `Space` or a screen reader. If the page saw the press begin, it must have begun after the settle time, on the same button, for the same request. If it saw no press begin, as can happen with a screen reader, the click alone is enough once the settle time is over. Repeated key events are ignored. |
| S6 | No global approve shortcut. `Shift+A` and `Shift+D` work only while focus is in the bay, never in a text field. `Shift+A` works only for a **single passive or active_safe** request. If part of that request has not been in view, or is folded, the first press approves nothing. It unfolds the text, moves to the controls and says so (8.7). |
| S7 | After a decision nothing opens by itself. |
| S8 | **A newly shown decision control always settles first (S4).** This is a rule about time, because positions cannot be guaranteed in scrolling content. Where the layout allows it, a control that opens something is also kept away from the place of Deny and Approve. |
| S9 | There is no "approve all". A **frozen group** (8.5) is a list of named requests and never grows. |
| S10 | Deciding needs a live, verified connection. Nothing is stored in the browser to be sent later. |
| S11 | A decision without a server reply is **not confirmed**, and is never shown as approved. It is looked up, not sent again. |
| S12 | Expired, withdrawn, replaced and already decided requests lose their controls and say why. Expiry means not run. |
| S13 | There is no Approve control if the **scope decision** is missing, undecided or "out of scope" for **any** item in the request, or if any part is hidden because it was not served through the redactor. A missing or unknown **risk level** gets three steps with typing. |
| S14 | Silence is never consent. No default button, and no countdown that ends in approval. |
| S15 | One request accepts one decision. The first wins, and a second window is told what was decided. |
| S16 | **Stopping.** In the window where Stop is confirmed, Approve is off at once. From the moment the server has accepted the stop, **the server refuses every approval for that job, from any window** (contract B, 8.12). Deny stays available until the server has accepted the stop, as long as the server answers. |
| S17 | **Once Approve has been removed, only the operator brings it back.** Never a timer, a reconnect, a late reply or a message. |
| S18 | **Changing automatic running never releases a waiting request.** It applies only to steps proposed later (8.11). |
| S19 | **No live view without Stop and approval.** A job that cannot be stopped from here is neither shown live nor decided here. |

### 8.3 What a request shows

The same fields, in the same order, on Live job and on Approval queue:

1. Action and request ID. If it replaces another: "Replaces #‹id›", with the changed fields named, if the backend supplies them.
2. Where: **every** item the action touches. With no item: "No single item. This acts on the job."
3. Scope: decision and rule, **for each item**. An action without an item needs its own scope decision from the server.
4. Risk: plate, level name, plain description, reason
5. Why it is proposed
6. Expected effect
7. Exact action: complete. **Unfolded for active_noisy, intrusive, destructive and unknown.** For passive and active_safe it is unfolded up to three lines. A longer one shows "‹n› more lines".
8. Proposed by, time, time left
9. What happens if denied
10. Whether it can be taken back
11. Deny, Approve

The controls come **after** the facts and are not pinned. If the request is taller than the bay, "More below" is shown at the edge.

### 8.4 Steps follow the five risk levels

The mapping belongs to the **names**. It never moves because of a setting.

| Risk level | Position | Steps, single | Group | Steps, group | Automatic | `Shift+A` |
|---|---|---|---|---|---|---|
| `passive` | 1 of 5 | 1 | Up to 20 | **2** | If enabled | Yes |
| `active_safe` | 2 of 5 | 1 | Up to 20 | **2** | If enabled | Yes |
| `active_noisy` | 3 of 5 | 2 | Up to 10 | **2** | If enabled | No |
| `intrusive` | 4 of 5 | 2 | Never | – | Never | No |
| `destructive` | 5 of 5 | 3, with typing | Never | – | Never | No |
| missing or unknown | ? | 3, with typing | Never | – | Never | No |

| Steps | What the operator does |
|---|---|
| 1 | "Approve" |
| 2 | "Continue to approve", then "Confirm approval" under a sentence that restates the action, the risk and the item or items |
| 3 | As above, and type the item name. If the name is long or redacted, or there are several items or none, type the short code shown with the request. |
| Deny, single | One step at every level. A reason is optional and asked afterwards. |
| Deny, group | **Two steps,** like approving, because the effect on the job may not be known. |

**A group always has a confirmation.** "1 step" for passive and active_safe applies to a single request only.

Approve and Deny have the same size, outline and weight. Neither is filled, so the design does not push toward approval.

**Hold-to-approve was rejected.** Screen-reader clicks have no press duration. `a11y-press-keyboard-parity` describes a fallback for touch long presses, so touch alone would not rule it out. The decision rests on screen-reader use and is our judgement.

### 8.5 Frozen groups, the main path

Nothing runs automatically by default, so many identical requests may wait. Reviewing them together is the normal way of working, not an exception.

**A set** is what the server reports as identical. **A group** is a set, or part of one, that the operator has opened. Its membership is then fixed.

**What may be in one set:** requests of the same job with the same action type, the same **true** values in every parameter apart from the item, and the same risk level. Levels are never mixed. The server decides this, not the browser (contract A, 8.12).

**What is decided one at a time:**
- intrusive, destructive, missing or unknown risk
- no scope decision, or anything other than "in scope"
- hidden content
- several items or none
- an item whose name contains a removed value, because the operator could not tell which item is meant
- anything the server could not compare

**Flow**

1. The queue shows one row for each set: action, risk, "‹n› identical", time of the oldest. The row is one button, "Review group". Opening it is the only way to create a group.
2. **Membership is frozen at that moment.** Later identical requests stay in the queue and never join. If the set is larger than the limit, the group takes the oldest ones and says "20 of ‹n›".
3. Focus goes to the group heading. The next Tab stop is **"Go to decision"**.
4. Shared facts are shown once, including "All in scope by ‹rule›" if it is the same rule, and the exact action.
5. **Every member is listed, one line each,** in order of arrival: number, "Include", item, unfold. Item names are never cut. A long name takes a second line. No member is behind "more".
6. **What differs is written under the member:** another scope rule, another reason or effect, "New item", "Failed here before", little time left. A line above the list says "‹n› of ‹n› have something different" with "Go to the first".
7. Each member can be unfolded to the full fields of 8.3.
8. "Include" is on by default. A member that is left out stays in the queue.
9. The buttons carry number and level: "Deny these ‹n›", "Continue to approve these ‹n›, risk passive".
10. The confirmation restates the action, the level, the number and all included items. If members have not been on screen, it says so: "‹n› of these have not been on screen." `Shift+A` does not work for groups.
11. The decision is sent with the set ID and the list of request IDs. The server judges **each request separately**.

**"Go to decision" skips reading, not members.** It saves key presses. It neither folds nor hides anything, and the confirmation lists every included item again.

**While a confirmation is open**
- Changing an "Include" box closes it. Focus stays on the box, and the new number is announced.
- If a member is replaced, expires or is decided elsewhere, it closes too. The member is marked and leaves the count. Approve is gone until the operator activates "Review the remaining ‹n›".

If one member remains, it is opened as a single request. If none remain, the group closes with a status line.

**Partial results:** each member shows its own result: Approved, Denied, Refused with the reason, or Not confirmed. The outcome line gives the totals: "‹n› approved, ‹n› refused, ‹n› not confirmed."

How a group of 20 fits in the bay, and the key presses, are in `pages.md`, page 5.

### 8.6 Semantics, keyboard and focus

| Part | Element and role | Name or state |
|---|---|---|
| Hold column | `aside`, a landmark | "Hold" |
| Queue | `ul` of native buttons, one Tab stop, arrows, Home and End between rows | Request: "‹action› on ‹item›, risk ‹n› of 5, ‹level›, waiting ‹time›". Set: "Review group: ‹action›, risk ‹n› of 5, ‹level›, ‹n› identical". |
| Bay | `section` | Labelled by the heading, which has `tabindex="-1"` |
| Facts | `dl` | |
| Approve, Deny | Native `button` | Visible word first, then the target: "Approve, ‹action› on ‹item›". Described by the take-back sentence. |
| During settle time | `aria-disabled="true"`, can still be focused | Described by "Available in a moment" |
| Confirmation | `div role="group"` labelled by its sentence | |
| Group members | `ol`, each with a native checkbox and an unfold button with `aria-expanded` | "Include ‹item›, #‹id›" |
| Decision heading | `h3 tabindex="-1"`, directly before Deny | "Decision on ‹n› requests" |
| Outcome line | `p tabindex="-1"`, not a live region | |
| Band | `section`, "Job status". Its status line has `tabindex="-1"` and is not a live region. | |

**Order:** heading, "Go to decision" (groups only), facts, exact action, members, decision heading, Deny, Approve.

Inside the member list, `Up`, `Down`, `Home` and `End` also move between "Include" boxes. This is an addition. `Tab` always works, and no composite role is used.

| Event | Focus goes to |
|---|---|
| Open a request or group | Its heading |
| "Go to decision" | The decision heading. `Tab` then reaches Deny, then Continue. |
| "Continue to approve", "Deny these ‹n›" | The restated sentence |
| "Go back", or `Escape` in the confirmation | The button that opened it |
| **Approve, Deny or Confirm** | **At once** to the outcome line, which reads "Sending your approval of #‹id›." |
| **Server reply** | **Nowhere.** The text changes and the result is announced. |
| Refused, or not received | Nowhere. "Open again" is the next Tab stop. It opens the request afresh. |
| Open request is retired or expires | Only if focus was on a removed control: to the status line. Otherwise nowhere. |
| "Open the new request" | The new request's heading |
| Reveal inside a request | The heading of the revealed content. "Continue with this request" comes after the content. |
| "Continue with this request" | The decision heading. Approve settles. |
| `Escape` in the bay | The queue row, or the queue heading if the row is gone |
| `Escape` while sending | The same. The decision moves to "Not confirmed yet" in the Hold column. It is not cancelled. |
| A focused queue row is retired | Nowhere. The row stays, says why, and is removed after focus and pointer have left the queue. |

**Stop**

| Event | Focus goes to |
|---|---|
| "Stop job" in the header | The question in the band |
| "Keep running", or `Escape` in the band | "Stop job" in the header |
| **"Confirm stop"** | **At once** to the band's status line: "Sending stop." |
| Accepted, stopping, stopped, refused, not confirmed, finished first | **Nowhere.** The line changes in place, and the change is announced. |
| "Try again" | The band's status line |
| Stop takes effect while focus is on a control in the bay that is removed | The bay's status line, which takes the place of the controls |
| "Turn off" for automatic running | The text "Automatic: ‹state›" beside it |

`Escape` is ignored during text composition, and it closes only the innermost thing. After the outcome line, the next Tab stop is "Open next (‹n› waiting)", which opens the next set or request.

### 8.7 Announcements

There are two live regions in the app shell, one polite and one assertive. Live job and Approval queue have no modal dialogs, so the regions always stay available there.

| Event | Message | Region |
|---|---|---|
| Arrivals, bay closed | "‹n› new requests. ‹n› waiting." At most once every 20 seconds, adjustable | Polite |
| Arrivals, bay open | Nothing. One summary when the bay closes. | Polite |
| Press during the settle time | "Not sent. Approve is available in a moment." | Polite |
| Approve becomes available, while it has focus or after an early press | "Approve is available." | Polite |
| First `Shift+A` with unseen or folded parts | "Not approved. Part of this request had not been on screen. It is shown now. Press again to approve." | Polite |
| "Include" changed during a confirmation | "Confirmation closed. ‹n› included." | Polite |
| Result | "Approved. ‹action› on ‹item›." / "Denied…" / "Refused: ‹reason›. Nothing was approved." | Polite |
| Group result | The totals | Polite |
| Open single request replaced | "This request was replaced. Nothing was approved." | Assertive |
| **Member of the open group changed** | "‹n› of this group was replaced" or "expired". "Nothing was approved. Review the remaining ‹n› to continue." | Assertive |
| Open request expired | "This request expired. It was not run." | Polite |
| Time left on the open request: two minutes, 30 seconds | "‹time› left on this request." | Polite |
| Content revealed inside a request | "Content revealed. Read it, then choose Continue with this request." | Polite |
| Connection lost while a decision is being sent or the bay is open | "Connection lost." and, if it applies, "Your decision is not confirmed." | Assertive |
| Connection back | "Connected again." and, if it applies, "Choose Continue with this request to decide." | Polite |
| Stop | "Stop requested." / "Stopping. Requests can no longer be approved." / "Job stopped." / "The server refused to stop this job." | Polite |
| Stop not sent or not confirmed | "Stop could not be sent. The job may still be running." / "We do not know if the stop arrived." | Assertive |
| Automatic running changed | "Automatic running is off." / "Automatic running: up to ‹level›." | Polite |
| Stage changes | "‹stage› finished." Can be switched off. Silent while the bay is open. | Polite |

Desktop notifications are optional, off by default, and contain only the number waiting.

### 8.8 Replaced, expired and undo

**Replaced.** The old request stays in the bay so the reader does not lose their place. Its controls are removed in the same update, and any press in progress is cancelled. It says: "Replaced by #‹id›. This version can no longer be approved." with "Open the new request".

If a message arrives with a known ID but different content, the interface treats it as retired, offers no Approve, and reports the fault.

**Expired.** "Expired at ‹time›. It was not run." If the backend allows it, "Keep this request open longer" is offered from two minutes before the end (WCAG 2.2.1). If it does not, the owner must record why the limit is essential. Time left is not part of the request's content, so extending it does not create a new request.

**Take back.** There is no honest undo in the browser, so none is simulated. If the backend can delay the start of an approved action, the outcome line offers "Take back" until it starts. Otherwise the request says "This cannot be taken back" before the decision.

**Deny.** It is not assumed to be harmless. The request says what denying does, in the backend's words. If those are missing: "This action will not run. The effect on the job is not known."

### 8.9 Connection loss and Stop

| Situation | What the band shows | Approve | Deny |
|---|---|---|---|
| Stream late: two heartbeats missed | "Last update ‹time›. Checking." | Removed | Removed |
| Stream down | "Not connected since ‹time›. The job may still be running." Job details add "Actions already approved may still run" and, only if automatic running is on, "Automatic steps may still run." | Removed | Removed |
| Lost while sending | As above. The bay says: "Not confirmed. We do not know if this arrived. Checking." It stays listed until resolved. | Removed | Removed |
| Looked up: received | Normal. The bay shows the recorded result. | None, decided | None, decided |
| Looked up: never received | Normal. "Not received. Nothing was decided." with "Open again" | After the operator opens it again | After the operator opens it again |
| Reconnected | Normal. The queue is loaded again, and replaced requests are retired (S3). An unchanged open request says: "Connected again. This request has not changed." | After **"Continue with this request"** | After the same step |
| Stop confirmed, no answer yet | "Stop requested ‹time›. Waiting for the server." | Removed | Available, if the server answers |
| Stopping | "Stopping since ‹time›. ‹n› actions still running." | Removed | Removed: waiting requests are retired |
| Stop refused, or never received | The reason | After **"Continue with this request"** or opening again | Available |

Stop itself is specified in `pages.md`, page 4.

### 8.10 What this protects against, and what it does not

It protects against presses that were already on their way, against approving changed text, and against unclear results. It does **not** prove that someone has read the request. Repetition turns any step into a habit, and a queue of similar groups is a repetition too. The reading test in roadmap phase 2 has a pass mark that is set before it is run.

The browser is not a safety control. The server must enforce scope, expiry, permission, immutability and the three contracts in 8.12.

### 8.11 Automatic running

**Nothing runs automatically by default.** Two controls decide together, and the stricter one applies.

| Control | Where | Choices | Starts at |
|---|---|---|---|
| **Engagement ceiling** | Scope and settings, next to the scope rules | Off, up to `passive`, up to `active_safe`, up to `active_noisy` | Off (our proposal) |
| **This job** | Start a job, and Scope and settings | The same, but nothing above the ceiling | **Off, for every new job** |

- **Intrusive and destructive are a sentence, not a disabled option:** "Intrusive and destructive actions always need your decision."
- **What applies is always visible** above the Hold column: "Automatic: off", "Automatic: up to active_safe", or "Automatic: up to passive, limited by the engagement".
- **Turning it on or up** needs a confirmation that names what will run without asking. It is done in Scope and settings, never in the queue, and is never suggested because the queue is long.
- **Turning it off** is one action on the live page. It is also offered when a stop is refused or not confirmed.
- **If the ceiling is lowered during a job,** the job's own setting is lowered with it at once. Automatic steps that have not started and are now above the limit become waiting requests. Steps that are running are not cut off, and the page says so.
- **If the ceiling is raised,** no job changes. A job that was lowered does not go back up by itself.
- **Waiting requests are never released by any change** (S18).
- **Never automatic, whatever the setting:** intrusive, destructive, missing or unknown risk, out of scope, scope not decided, hidden content, and any step of a job that is stopping.
- A change is shown only after the server has confirmed it. Without a connection: "Last known: ‹state›." If the server does not supply it: "Automatic: not known. Steps may run without asking."
- Every change is an entry in Activity and in the job record: who, when, from, to.

### 8.12 Three safety contracts

Each can be tested **against the server alone**, without this interface. They hold even if the browser has a fault.

#### Contract A: identity of grouped requests

| | |
|---|---|
| **Rule** | Two requests belong to the same set only if the server has compared the **true underlying values**: same job, same action type, same risk level, and same value in every parameter apart from the item. Redacted or displayed text is never used. Different values that mask to the same text are different sets. |
| **Who enforces it** | The server. It returns an opaque **set ID** with each request. The browser groups by that ID only, and never compares texts itself. The ID is random and belongs to one job. It is not a hash of the values, so that nobody can test guesses against it. |
| **At the decision** | The browser sends the set ID and the request IDs. The server checks again that all of them belong to that set, that the level may be grouped, and that the limit for the level is kept. If not, the **whole list** is refused and nothing is approved. If single members have since been replaced, have expired or were decided, only those are refused. |
| **What the interface shows** | Values were removed: "Contains removed values. The server reports them as the same for all members." Two sets look alike: the server marks them, and each says "Looks the same as another set. They differ in a value that was removed. Review them separately." It does not say which value. |
| **If refused** | "Refused: these requests are not one set. Nothing was approved." with "Open again". |
| **If data is missing** | No set ID means no group: "To be decided one at a time. The server could not compare these requests." |
| **Trade-off, stated** | Telling two look-alike sets apart reveals that hidden values **differ**, though not what they are. Hiding this would mean approving different actions as if they were one. The operator's safety comes first. Set IDs and the look-alike mark are for the operator only. They are never in reviewer pages, reports, exports or logs. |
| **Accepted when, without the interface** | 1. Two requests with different true values and the same masked text get different set IDs. 2. Two with equal true values get the same one. 3. A list that mixes two sets is refused, and no member is recorded as approved. 4. With comparison switched off, there are no set IDs and every list decision is refused. 5. A list of 21 passive, 21 active_safe, 11 active_noisy, or 2 intrusive, destructive or unknown requests is refused. 6. The same values in two jobs give different set IDs. 7. No set ID appears in a reviewer's response, or in an export. |

#### Contract B: no approval while a job is stopping

| | |
|---|---|
| **Rule** | The server keeps **one numbered order of events for each job**. The decisive event is **"stop accepted"**, at the moment the server records it. It is not the press and not the arrival of a message. Every approval that is not recorded before that number is refused, from every window. After it, no action starts, approved or automatic. |
| **Who enforces it** | The server. The browser also turns Approve off, but only as a courtesy. |
| **Approval recorded just before** | It stays recorded as approved. If its action has **not started**, it does not start: "Approved. Not run. Cancelled by stop." **Stop wins over an approval that has not started.** If it has started, it ends or is interrupted and reports which. |
| **Group decision that crosses a stop** | Each member has its own number. Members before the stop are recorded and then cancelled if they have not started. Members after it are refused. The outcome line gives the totals. |
| **Second window** | Its approval is refused in the same way, even if its page has not yet heard of the stop. The refusal carries the job's state, and the page changes to "Stopping". |
| **"Stopped" means** | No action of this job is running, none will start, and the server has confirmed both. |
| **What the interface shows** | The band says "Stopping since ‹time›, requested by ‹name›". In the bay, a status line replaces the controls in space of the **same height**, so nothing moves: "The job is stopping. This can no longer be approved." If focus was on a removed control, it goes to that line. Otherwise it stays. |
| **If refused** | "Refused: the job is stopping. Nothing was approved." |
| **If data is missing** | If the server does not report whether a job can be stopped, or in which state it is, there is no Approve and no live view (S19). |
| **Accepted when, without the interface** | 1. Approvals and a stop are sent from two clients at almost the same time, many times over. In every run the record has one clear order. 2. No approval has a number after "stop accepted". 3. No action starts after "stop accepted". 4. Every approval recorded before it ends as finished, failed, interrupted or cancelled, and none is without a status. 5. The same holds for group decisions, for automatic steps, and after a server restart during the stop. 6. "Stopped" is never reported while an action is running. |

#### Contract C: reveal, then continue by hand

| | |
|---|---|
| **Rule** | After content inside a request has been revealed, there is **no Approve** until the operator activates **"Continue with this request"**, which stands after the revealed content. No time, no scrolling and no message replaces this step. If several parts are hidden, all must be revealed first, and one "Continue" follows. |
| **Who enforces it** | Both. The browser does not show Approve. The server records "Continue" as an event of its own, and an approval must name the reveals and that event. |
| **Settle time** | It starts **after** "Continue" and only guards against a second press that is already on its way. |
| **If the content hides again** | Approve goes with it. It needs a new reveal, with a new record, and a new "Continue". |
| **If refused** | "Refused: this request was revealed but not continued. Nothing was approved." with "Open again" |
| **If data is missing** | If the server cannot record the reveal or the "Continue", the request can only be denied: "Part of this action is hidden. It cannot be approved here." |
| **Accepted when, without the interface** | 1. An approval of a request with hidden content and no reveal record is refused. 2. With a reveal but no "Continue", it is refused, **however much time has passed**. 3. A "Continue" from before the latest reveal does not count. 4. A reveal or "Continue" by another person, or for another request, does not count. 5. With both, in the right order, it is accepted. |

### 8.13 Every timer, checked against S17

| Timer or event | What it does now | Can it bring Approve back? |
|---|---|---|
| Settle time after opening | Ignores early presses on a request the operator has just opened | No. The operator opened it. |
| Settle time in a confirmation | The same | No |
| Window regains focus | Approve was never removed and nothing has changed. For 800ms, presses are ignored, so that the click that returns to the window decides nothing. If anything did change, the request is retired. | No |
| Connection late or lost, then back | **Changed in revision 3.** Approve was removed. It used to return after the settle time. It now waits for "Continue with this request". | No |
| "Open again" | Opens the request afresh, by the operator's action | No |
| Stop refused or never received | **Changed in revision 3.** Waits for "Continue" or opening again | No |
| Reveal | **Changed in revision 3.** Contract C | No |
| Group member changed | Waits for "Review the remaining ‹n›" | No |
| Request expires, revealed content hides after 10 minutes | Only removes | No |
| Extending the time of a request | Keeps what is there. It never brings back an expired request. | No |
| "Still stopping" after one minute | Changes a sentence | No |
| Delay before an approved action starts (take back) | Comes after the decision | No |

## 9. Graph

Details are in `pages.md`, page 4.

- Positions are written once. The system never moves a placed node and never moves the view.
- **Items** are nodes. **Actions** are a second, smaller kind of node in a reserved lane beside their item. They have another shape, the word "Action", and their own count.
- Automatic steps, if enabled, share one node for each item, with a count.
- The outline holds everything the graph holds.
- **At about 960px the graph is the default and gives the overview. The outline gives the detail, one key away (`o`).**

## 10. Streaming log

- Follows at the end. Scrolling, selecting, finding or focusing pauses it. It never resumes by itself.
- Batches of at most four a second, with no animation. Not a live region.
- `[redacted]` marks a value that the redactor replaced. It can never be revealed from there.
- **Raw output that was not served through the redactor is hidden and not sent to the browser.** The dashboard derives this from the source, because the backend supplies no status. The operator can reveal one block at a time, and the server records it. Reviewers cannot. See `design-system.md`, section 5.

## 11. Scope and progress

Every item has one scope state: **Out of scope**, **In scope, not yet checked**, or **In scope, checked**. Finer facts sit under these three. A missing decision is shown as **Scope not decided**, which is an absence of data, not a fourth kind of scope. It is never counted as in scope. Exclusions always win. See `design-system.md`, section 4.

## 12. Component styling

Flat surfaces, 1px rules, 2px radius, shadows on overlays only. Icons from Lucide (licence to be verified).

## 13. Motion

Motion appears only where state changes. The signature move is the approved summary crossing the line and landing in the stream. Every row in `motion-spec.md` has a reduced-motion version.

## 14. Small screens

- **900 to 1023px:** bay, graph and log together.
- **768 to 899px:** the bay beside one pane that can be switched.
- **320 to 767px:** one column. The bay is its own page.
- **Below 484px in height:** no fixed heights and no sticky bars. The page scrolls. **This includes an ordinary case:** a 1920 by 1080 screen at 200% zoom gives about 960 by 455. The three panes are then not visible together.

## 15. Accessibility

Target: WCAG 2.2 AA. Not yet tested with any assistive technology.

## 16. Performance and stack

React, Vite, TypeScript, Tailwind with CSS variables, the browser's own dialog and popover, React Flow or a small graph of our own (compared before it is built). Plan: 225KB or less for the live page, hard limit 250KB. See `tech-and-budget.md`.

## 17. Risks

| Risk | Response |
|---|---|
| Approving becomes a habit | Reading test with a pass mark, planted wrong requests, differences marked in groups |
| New IDs are confirmed by the owner. The links between old and new, the list of changed fields, and the event that retires the old request are not. | C1. Without the retiring event, no approval. Without the other two, the request only says that it is new. |
| The server cannot compare true values | No groups, so every request is decided one at a time. With nothing automatic this may be too slow for a busy job. |
| Action nodes crowd the graph | Three places for each item, a filter, and the stream as the full list |
| Two modes drift apart | Same tokens, same words, same marks. Only the layout differs. |
| The graph needs more space than reserved | Proof on recorded data before the graph is built |

## 18. Pattern IDs

See `traceability.md`. Most approval, graph, log, scope and reveal rules are **original / no source**.
