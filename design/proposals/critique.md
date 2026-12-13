# Critique: Aiszxen Engagement Dashboard proposals

Independent review by `design-critic`, 2026-12-12. I did not write the proposals.

**Read boundary (owner's instruction).** In `D:\Aiszxen` only `design\proposals\` was read. `design\project-brief.md` was not opened. The brief summary given with the task replaced it. Whether any backend feature exists is unknown to me.

**Method.** Desk review only. All 12 proposal files were read in full, then the Lithic notes behind the citations. Nothing was built or run. Layout figures below are my arithmetic from the stated widths. Statements about screen-reader keys and browser behaviour are general knowledge, not Lithic evidence.

Severity: **blocker** = settle in the spec before the affected phase is built. **Should-fix** = major. **Nit** = minor.

---

## Verdict

| Direction | Verdict |
|---|---|
| 01 Hold Line | **Keep as the recommendation, with conditions.** The rule "only the operator fills the bay" is the best idea in the set. The spec around it has six blockers, and the signature idea does not work on the main page as drawn. |
| 02 The Register | Not for the live job: it gives up the growing graph and puts requests off screen. It is the best reviewer and report view of the three. |
| 03 Survey Sheet | Not now. Highest cost, weakest phase 1, and two copies of everything. |

The gap between 01 and 02 is much smaller than 84 to 78 suggests. 01 wins because the primary user watches and decides at the same time, not because it is clearly better designed.

---

## Direction 01: blockers

### B1. A changed request has two contradicting models, and one of them re-arms Approve by itself
**Where:** `direction-01.md` 8.2 S3 and S4; `design-system.md` 7, Bay, "Changed"; against `pages.md` 5 ("#n, follows #n (changed)") and `comparison.md`, "Worth borrowing into 01".

In one model the request changes inside the open bay. In the other, the change is a new request that follows the old one. The backend contract depends on which is true.

The in-place model is unsafe. Sequence: the operator has read the request and is reaching for Approve. The content changes. 800ms later Approve becomes available again. The press arrives at 900ms and approves text nobody read. The settle time stops a press already in progress. It does not prove that the change was noticed. The change is also announced politely, so speech may still be queued when Approve returns.

**Fix:** choose the successor model. The open request becomes "Replaced by #n", loses its controls, and needs an explicit "Open the new version". If in-place revisions must stay, Approve stays off until the operator activates "I have read the change". Never re-arm on a timer after a change.

### B2. The record has no place for decisions or automatic steps on the Live job page
**Where:** `direction-01.md` 1 and 13; `motion-spec.md` row 6; `pages.md` 4, wireframe and "No requests" state.

The concept says an approved summary crosses the line and becomes an entry in the record. In the Live job wireframe the record holds stages, map and log. "Decided" sits in the Hold column, on the right. So the crossing has no destination, and an approved entry stays on the wrong side of its own line.

Automatic low-risk steps have the same problem. The empty bay says they "appear in the record", but nothing on that page shows them. The brief requires them to be shown. On the Approval queue page the metaphor breaks again: pending requests are on the left, against principle 1 in `design-system.md`.

**Fix:** add one compact strip to the Live job record: "Decisions and automatic steps", newest at a fixed end, each with number, action, item, and the rule or the decision. Approvals land there. Denials can stay right. On the queue page, either move Waiting to the right of the line or state openly that the line is not used there.

### B3. Out-of-scope items and unknown scope have no state, so the interface can imply scope
**Where:** `design-system.md` 4.6; `pages.md` 4 "Node content" and 9 "Check an item"; `direction-01.md` S13.

The scope checker recognises four answers, including "not covered by any rule, so not in scope" and "could not be decided". The map, outline, item page and coverage list know only "Excluded". A discovered item that no rule covers would therefore appear as "Not checked", which reads as in scope and waiting. The bay has an "Outside the scope" state but none for a missing scope decision. S13 covers missing risk only.

**Fix:** add "Not in scope: no rule includes it" and "Scope not decided" to the vocabulary, map, outline, item header and counts. Keep both out of the "Not checked" total. In the bay, a missing or undecided scope means no Approve control. Add this to S13.

### B4. Content with unconfirmed redaction is still displayed
**Where:** `pages.md` 4 "Copy" and 7 "Redaction".

If redaction is not confirmed, Copy and Download are turned off but the text or screenshot is still shown. The brief requires redaction in every view. Turning off a button also does not stop text selection and the normal copy key.

**Fix:** withhold the content by default: "Not shown. Redaction is not confirmed for this source." Whether an operator may override this is an owner decision. A reviewer never may. State in the contract that search and filtering on the server also run on redacted data, otherwise match counts can reveal a removed value. Phase 1 ships evidence, so this blocks phase 1.

### B5. The approval flow is not reliable with a screen reader as written
**Where:** `direction-01.md` S5, S7, 8.4 step 5 and 8.8; `design-system.md` 7, "Sending".

1. **S5 can lock people out.** It requires a press that starts and finishes on the same control. `a11y-press-keyboard-parity` says virtual clicks have no pointer press, and that Enter fires the click on key down. Applied literally, S5 rejects some screen-reader activations. This is the reason the director gives for rejecting hold-to-approve.
2. **Focus timing is not defined.** If focus moves when the server answers, it can be pulled away from the log or a search field the operator has moved to. If it moves at once, the line says "Sending", and the later change to "Approved" is never read, because 8.8 says no extra announcement is made.

**Fix:** S5 accepts a click without a press start if the request ID and revision shown match and the settle time is over. On activation, move focus immediately to the outcome line. Never move focus on a server reply. Announce "Approved", "Denied" or "Refused: reason" politely when the reply arrives.

### B6. Stopping a job is an afterthought
**Where:** `pages.md` 4, states; `tech-and-budget.md` 6; `roadmap.md` phase 2.

"Stop job" appears in the header and has a confirmation. It is missing from the backend requirements and from every roadmap phase. There is no word on what it does while disconnected or while an approval is unconfirmed, which is when the operator is most likely to want it. The disconnected band also does not say that the job may still be running and that low-risk steps may still run.

**Fix:** deliver Stop before or with approval (2b). Add it to the contract with a confirmed state. Show: "Stop requested", "Stopped at time", "Stop could not be sent. The job may still be running." Change the connection text to say that the job continues on the server.

---

## Direction 01: should-fix

### S-1. "No approve all" has no answer to volume
**Where:** `direction-01.md` S9 and 18; `handoff.md` question 5.

The shortest repeat path is Tab, Enter, wait, `Shift+A`. The pause costs little: 50 requests add about 40 seconds. The problem is that the rhythm never changes. It becomes a habit, and the rust fill appearing at 800ms becomes the signal to press. The settle time protects against accidents, not against approving without reading. The risk table treats this only as annoyance.

**Fix:** keep the ban on an unbounded "approve all". Add one controlled relief, if the owner accepts it: review a frozen group of requests with the same action and the same lowest approvable level, all in scope, every item listed, each bound to its own revision, with later arrivals never joining. Or let the operator change the automatic-run rule for that job in Scope and settings, away from the queue. Set a volume target in phase 0 and test 30 requests in a row with planted wrong ones.

### S-2. Deny is treated as harmless without evidence
**Where:** S4, S8, S9 and 8.3; `handoff.md` question 3.

The proposals call denying "the safe direction" and also ask the owner what a denial does to the job. Deny has no settle time. On a phone, the second tap of a double tap on a queue row can land on Deny, which sits first. There is no way back. S3 also makes the backend reject a stale revision, so a denial could fail.

**Fix:** give Deny a short guard after the bay fills (about 300ms), and apply S8 to "Open the oldest" and Deny as well. Accept a denial for any revision of the same request. Say next to Deny what follows: "This step will not run. ‹item› stays not checked."

### S-3. The two bays show different facts
**Where:** `pages.md` 4 and 5, wireframes; `design-system.md` 7; `direction-01.md` 8.4 step 3.

"Effect" appears on the queue page and in the component spec, but not in the Live job bay or the reading order. So the operator can approve on the live page with less information. Neither bay shows the exact parameters of the proposed action, which an expert will want. The controls are pinned, so Approve is available while facts are still below the fold.

**Fix:** one field list for both places. Add "Exact action", expandable and never shortened silently. If the facts overflow, show "More below", and place Approve after the facts instead of pinning it.

### S-4. Unconfirmed decisions and two windows are only half specified
**Where:** S11, 8.7; `pages.md` 5; `tech-and-budget.md` 6.

- There is no end state when the lookup says the decision never arrived.
- The single bay has no rule for opening another request while one is unconfirmed. The unconfirmed one could leave the screen.
- A client decision ID prevents sending the same decision twice. It does not settle opposite decisions from two windows.

**Fix:** "Not received. Nothing was approved. You can decide again", followed by a new settle time. Keep unconfirmed decisions in a visible list until resolved. Add "one request accepts one decision, the first wins, and the second sender is told which" to the contract.

### S-5. Expiry is a time limit, and nothing calls an absent operator
**Where:** 8.5, 8.8; `pages.md` 4.

Reading, three steps and typing a name, all against a timer, falls under WCAG 2.2.1 (Timing Adjustable), which the proposals do not mention. In long jobs the operator will be in another window, and the only outside signal is the page title.

**Fix:** offer "Keep this request open longer", or have expiry pause while the request is open. If neither is possible, record why the limit is essential. Add an opt-in local desktop notification and sound, with the count only and no item names.

### S-6. The Live job page is tight at 1280px and loses the concept in a half-screen window
**Where:** `pages.md` 4, Layout; `direction-01.md` 5, 14; `design-tokens.json` `grid`, `size`.

| Width | Space for the record | Result |
|---|---|---|
| 1280 | 1280 − 56 − 384 − 2 = 838px | Works. On a 720px-high screen, after the header, stages and two toolbars, map and log get roughly 240px each, about 12 log lines. |
| 1024 | 1024 − 56 − 336 − 2 = 630px | Map shows about three columns. Log text is about 45 characters after the line number, time and stage. |
| 960 (half of 1920, or 200% zoom) | One pane at a time | Bay, map and log can no longer be seen together. The bottom bar leaves the live page. |
| 320 | One column | Sound, apart from height, below. |

An expert tiling windows will often be at 960px. The motion spec also reserves room for the confirmation row so controls do not shift, which costs the bay well over 100px of blank space on every request.

At 400% zoom a 1280 by 720 screen is 320 by 180 CSS pixels. A fixed `100dvh` page with a header and bottom bar leaves almost nothing.

**Fix:** from 900px keep the bay beside one switchable pane. Let map or log be maximised with one key, and merge stages and workers into one line. Below about 480px height, drop fixed heights and sticky bars. Reserve confirmation space only for requests that need it. Add the 336px width to the tokens.

### S-7. The placement rule for the map does not scale with depth, and grouping breaks its own promise
**Where:** `direction-01.md` 9; `pages.md` 4, "Map behaviour".

- A band of 12 slots for every parent multiplies by level: 12, 144, 1,728. At 28px per slot the third column already reserves about 4,000px, the fourth about 48,000px. "Wastes space in lopsided trees" understates this.
- When child 13 arrives, do the 12 visible nodes disappear into a group? Then placed nodes did change. The same question applies at 400 nodes.
- A closed group could hide the highest severity, a waiting request, or an excluded item.
- The model assumes one parent per item. Items found twice have no rule.

**Fix:** groups take only the overflow (13 and later). Existing groups and nodes never change state without the operator. Allocate bands on demand below the last used slot. Every group shows its highest severity with the word, waiting count, and not-checked and excluded counts. Show secondary links only for the selected item. Prove it on recorded data before 2c. The outline must stay the complete route.

### S-8. The outline moves under the reader
**Where:** `pages.md` 4, "Outline", against `motion-spec.md` rule 2.

New children are added inside open branches, which pushes every row below. The outline is the main view under 1024px and for screen readers.

**Fix:** use the pattern from the Results page: "‹n› new. Show" in open branches as well as closed ones.

### S-9. The severity system is honest but slow to scan, and its top level looks like "waiting"
**Where:** `design-system.md` 3, 4.1, 4.2; `pages.md` 1 and 4.

- **Amber and the highest severity.** They measure 1.00:1 in dark. `Waiting` is a filled block with dark text, and so is the highest severity label. Only hue and the word differ, in neighbouring columns on Overview. This breaks principle 2.
- **The ramp does not get quieter in contrast.** On the dark page: 8.69, 6.83, 6.98, 7.19, **9.24**. In light: 6.99, 5.78, 5.87, 5.90, **8.12**. The lowest level has the strongest contrast in both themes.
- **The gauge is tiny.** Four cells in 16px are 3 to 4px each. Two and three cells are hard to tell apart at a glance.
- **Gauge alone.** The word appears on map nodes only from 100% zoom, against "every state has a visible text label".

**Fix:** in dark, fill the highest level with `#a3123f` and `#f2eeea` text (6.69:1), with a `#ff8fab` edge because that fill is only 2.26:1 on `surface-1`. Amber against this fill is 3.60:1. Use `text-3` for the lowest level. Make the gauge at least 20px high, or use a position scale. Group the results table by level by default. Time a "find the highest" task in greyscale before fixing the ramp.

### S-10. Coverage wording still hides partial coverage
**Where:** `design-system.md` 4.6; `pages.md` 2, 3, 6.

The separation of "not checked" and "checked, nothing found" is the strongest part of the spec. Three gaps remain:
- "Based on ‹n› of ‹n› items checked" hides partly checked items, although items have several kinds of check.
- "Not checked" gives no reason. Denied, expired, failed and never attempted mean different things to a reviewer.
- A dashed edge marks not checked, excluded, unknown, redacted and unrecognised severity. On the map, not checked and excluded differ only by a corner mark.

**Fix:** "‹n› fully checked, ‹n› partly, ‹n› not checked." Add the reason. Reserve dashes for not checked and give excluded a solid inverse mark. Say whether results on items excluded later still count in totals and exports.

### S-11. Announcements can run without pause
**Where:** `direction-01.md` 8.8, 10.

Batching every two seconds still allows speech every two seconds in a busy job, while the user is reading a request. The message for pressing Approve too early and the default stage announcements are missing from the table. "One polite region" also cannot carry the assertive message.

**Fix:** no arrival messages while the bay is open; give one summary when it closes. Set a minimum interval of about 20 seconds otherwise, adjustable. Add the missing messages. Use two regions, both outside the part hidden by dialogs.

### S-12. The Hold column is not constant, and the look is close to a default
**Where:** `direction-01.md` 1 and 5 against `pages.md`, "Shared shell"; `direction-01.md` 3, 4.

Section 1 promises the column "on every engagement page, at the same place and width". `pages.md` makes it a 56px rail on all pages but two, and puts the line in the middle on one of those two.

**Is the rust line a real idea?** The behaviour is. The picture is not there yet. Without B2 this is a left nav, a main pane and a right inspector with a coloured border. Warm off-white (`#f6f3ef`), terracotta and Plex are also a common generated look at the moment, though rust comes from the brand. Not found anywhere: gradients, glass, purple-blue, glow, bento, pills, decorative 3D, hacker styling.

**Fix:** correct the promise. Make the line carry information: waiting requests attached to it at the right, decisions leaving marks on the left. Judge it with a greyscale screenshot: if the idea disappears without the rust, it is decoration.

### S-13. Phase 1 is useful but thinner than claimed
**Where:** `roadmap.md` phases 1 and 3; `comparison.md`, "Fit with a read-only phase 1".

Results, evidence and coverage have value on their own. But the coverage data is itself marked as a blocking backend need, decisions appear only "if the backend has them", and Compare is moved to phase 3 although it is read-only and mainly for the reviewer. Phase 1 then contains none of the signature idea. The comparison marks 03 down for exactly that. There is also no live channel in phase 1, so "Running" could be out of date.

**Fix:** confirm coverage data first and define phase 1 without it: an explicit "No coverage data" on every count. Move Compare to phase 1 or 1b. Label job states "As of ‹time›".

### S-14. The budgets do not add up at the upper end
**Where:** `tech-and-budget.md` 1 to 3.

- **Initial JS:** the listed libraries total 67 to 109KB, or up to 117KB with the list library. The 95 to 125KB estimate leaves little room for nine pages. Route splitting is not mentioned.
- **Live job:** 95 to 125, plus graph 50 to 60, Motion 18 to 35 and list 4 to 8, is 167 to 228KB against a 220KB limit.
- **Fonts:** Overview needs weights 450 and 600 plus Condensed at once. With 500 and 600 counted together that is 60 to 100KB, against "at most 60KB before first render".

**Fix:** split by route from phase 1. Start with Sans 450 and 600 and Mono, and leave Condensed out until it earns its place. Build the crossing with the browser's own animation API unless Motion proves necessary.

### S-15. The backend contract is incomplete
**Where:** `tech-and-budget.md` 6, compared with `pages.md`.

The file says clearly that its list is requirements, not findings. But pages rely on items that are not in it: stop job; reason, effect and exact action; records of automatic steps with the rule; decision numbers and who decided; scope check, preview and save; comparison between jobs; stage and worker counts; withdrawal and replacement links.

**Fix:** add them, each with "exists, missing or unknown" and the fallback shown to the user.

---

## Direction 01: nits

| # | Where | Issue and fix |
|---|---|---|
| N1 | `direction-01.md` 6, 8.2 S6 | `Shift+A` and `Shift+D` are character shortcuts under WCAG 2.1.4. Say that the off switch covers them too. Allow remapping. |
| N2 | 8.4 | In the reading modes of common screen readers, `q`, `l`, `m`, `a` and `d` are navigation keys and may never reach the page. Document the Tab and landmark route as the main one for those users. |
| N3 | `design-system.md` 7, "One control: open"; `pages.md` 5 | The queue row also has a "Select to deny" checkbox. That changes the keyboard model. Use a separate selection mode, and name the ARIA pattern. |
| N4 | 8.5 against `motion-spec.md` rule 3 | One file moves focus when a row leaves, the other keeps an empty line until focus leaves the queue. Pick one. |
| N5 | `motion-spec.md` rows 10 to 12 | Four batches a second of up to 20 fading nodes is constant flicker. Allow one fade a second, and insert the rest without one. |
| N6 | `motion-spec.md` row 6 | A moving element will be clipped by the scrolling panes. Plan a top layer. Keep the text still and readable during focus on the outcome line. |
| N7 | `direction-01.md` 12 | Only Approve gains a fill, which nudges toward approval. Test equal emphasis. |
| N8 | S4 | Start the settle time when the full content is visible, not when loading begins. |
| N9 | 8.4 step 6 | Say what Escape does while a decision is being sent. Suggestion: it closes the view, and the decision moves to the unconfirmed list. |
| N10 | 8.2 S4 | Say that Confirm approval follows the same settle rule after a window change. |
| N11 | `roadmap.md` 2b, phase 3 | "Deny selected" belongs to S9 but ships in phase 3. Say so in section 8. |
| N12 | `roadmap.md` phase 2 | Repeat the 320px, 200% and 400% checks for the live page and bay. They are listed for phase 1 only. |

---

## Approval sequences, step by step

| Sequence | Result as specified |
|---|---|
| Request arrives during a key press | **Safe.** S1 and the separate bay hold. This is the best part of the design. |
| Request changes while open | **Not safe enough.** B1. |
| Request expires while open | Good. Controls go, focus has a target, "not run" is said. Missing: a way to ask for more time (S-5). |
| Press during the settle time | Safe. The message needs to be announced (S-11). |
| Many decisions in a row | Safe from double clicks, open to habit (S-1). |
| Double tap on a row, small screen | Approve is safe. **Deny is not** (S-2). |
| Same request open in two windows | Mostly covered. "First wins" is missing (S-4). |
| Connection lost after pressing Approve | Good principle, incomplete ending (S-4). Stop is undefined (B6). |
| Focus after a decision | Good target, undefined timing (B5). |

**Does the 800ms settle protect?** Yes, against a press that was already on its way. No, against an unnoticed change or a habit. It is accessible, since it requires no speed or holding, provided the early-press message is spoken. It is tolerable at volume in pure time. It should be tested between 400 and 1,000ms.

**Is approving satisfying?** Partly. The distinct steps, the sentence "Approved. ‹action› on ‹item›" and the crossing after the server's answer are a good basis. Without a destination for the crossing (B2) the reward is missing on the page where it matters.

---

## Direction 02: The Register

**Blocker, if chosen**
- **No growing graph** (section 9). The brief asks for one. A still drawing with "Redraw" is a change of requirement, not a design choice. *Fix:* owner waiver, or a live outline as the accepted replacement.

**Should-fix**
- **Requests off screen** (section 8). The director admits this. The primary action hangs on one sticky line. *Fix:* a fixed signing area, which is the 01 bay.
- **The Sign button has no fixed place.** It sits wherever the entry is, so "S1 to S14 apply unchanged" is not true in spirit. S3 and S4 also do not match "a changed request becomes a new entry", although that rule is the better one.
- **Density.** Text at 17px in a 72-character column suits the reviewer, not the operator.
- **One continuous register, but paged by stage** (sections 1, 15, 18). These conflict, and stages that run in parallel have no defined numbering order.
- **Light amber mark:** 2.15:1 on white without an edge rule. *Fix:* use the edge from 01.

**Nit:** `n` and `p` are also single-key shortcuts and need the off switch.

## Direction 03: Survey Sheet

**Blockers, if chosen**
- **No phase 1 of its own** (section 18). The first delivery would be a different product.
- **The scope boundary can mislead** (section 11). Position means "found from", so a drawn border suggests a relation the rules do not have. The brief forbids implying scope. *Fix:* mark scope per item and drop the border.

**Should-fix**
- **Pins and severity marks share the map at 1.00:1** in dark (`#f59e0b` and `#ff8fab`). The file does not mention it.
- **Amber pin in light:** 1.80:1 on the sheet with no edge rule.
- **The slip at bottom centre and the log drawer at the bottom** compete for the same place. No rule is given.
- **Area merging** contradicts "neighbours never move".
- **Motion** exceeds the 15% by the director's own account.
- **Every state must be built twice,** which the estimate does not include.

## Are the three directions distinct?

**In structure, type and reading model: yes.** Fixed panes, a document and a map lead to different work. **In approval and colour: no.** All three use rules S1 to S14, the same step levels and identical accent values (`#d18a67`, `#f59e0b`, `#7fb0d9`, `#05a5c4`, `#ff8fab`). The owner is choosing where approval sits, not between different ways of approving. That is defensible for safety, but `comparison.md` should say it.

---

## Contrast

- **01:** already verified by the orchestrator. Not repeated.
- **02 and 03:** I recalculated all 72 published ratios by hand with the WCAG 2.x formula. **All match to two decimals.** A script should still confirm them if either direction is chosen.
- **Not in the tables of 02 and 03:** amber against severity is 1.00:1 in dark in both. Light amber marks fail 3:1 without an edge, as above.

## Motion

Every row in the 01 table states a job, and every row has a reduced-motion version. That is better than usual. No loops, no rolling numbers, no animated log. Open points: B2, N5 and N6, and the layout movement of queue rows (below). Motion is loaded mainly for three rows of the table.

---

## Citation check

All cited pattern IDs exist, and their files are real notes. I compared the 26 rows of "Supported by Lithic" in `traceability.md` with the notes themselves.

| Result | Count | Rows |
|---|---|---|
| Supported | 22 | All others |
| Partly supported | 3 | See below |
| Not supported | 1 | See below |

- **Partly: no hold-to-approve** (`a11y-press-keyboard-parity`). The facts are right. The note also describes a fallback that handles the skipped click, so "would behave inconsistently" is stronger than the source. The decision is still sound.
- **Partly: focus never falls to the body** (`a11y-overlay-focus-management`). The row says both libraries handle removal of the focused node. The note describes this for Radix only.
- **Partly: layout motion for queue rows** (`compare-layout-animation`). The same note is cited one row earlier against layout motion in live lists, and the queue is one. Waiting for pointer and focus to leave helps, but does not show that the operator is not reading it. Suggestion: no movement.
- **Not supported: plain figures for counts** (`motion-rolling-digit-counter`). `motion-spec.md` says the note recommends plain text for values that change very often. The note says that for values changing *every frame*. For small, frequent steps such as live stats it recommends the odometer. Keep the plain number, but mark it as own judgement.

Five further claims outside that table: three hold (Literata's proportional figures, the Roboto Flex grade axis, the 122KB serif from the Astheno retro). One is partial: `motion-velocity-preserving-interruption` covers springs, while 03 specifies a timed 400ms camera move. One is not in the note: that Plex at weight 450 "holds up better at 13 to 14px on dark".

The "Original, no source" list is honest and important: the settle time, friction steps, graph, log and announcement rules, which are the riskiest parts, have no Lithic evidence at all.

---

## Scores

My judgement, also not measurement.

| Criterion | Max | 01: director / critic | 02: director / critic | 03: director / critic |
|---|---|---|---|---|
| Visual | 20 | 16 / 14 | 14 / 13 | 18 / 17 |
| Originality | 15 | 13 / 10 | 12 / 12 | 12 / 11 |
| UX | 20 | 18 / 15 | 14 / 11 | 12 / 10 |
| Motion | 10 | 9 / 7 | 6 / 6 | 8 / 7 |
| Brand fit | 10 | 9 / 8 | 8 / 6 | 7 / 6 |
| Feasibility | 10 | 7 / 6 | 9 / 8 | 4 / 4 |
| Performance | 10 | 8 / 7 | 10 / 9 | 5 / 5 |
| Accessibility | 5 | 4 / 3 | 5 / 4 | 2 / 2 |
| **Total** | **100** | **84 / 70** | **78 / 69** | **68 / 62** |

- **01 Originality, −3:** the most familiar layout got the highest score. The original part is behaviour, and it is not complete in the wireframes.
- **01 UX, −3:** B1, B2, B5 and the 960px case.
- **01 Motion, −2:** the signature move has no destination.
- **02 UX and Brand fit, −3 and −2:** weak for the primary user's main task, and less of an instrument.
- **One point is not a ranking.** The choice rests on who the primary user is.

## Would I change the recommendation?

**No. Keep 01, on condition that B1 to B6 are settled.** It is the only direction that shows the job and the decision together, and its central safety rule survives scrutiny. I would change the reasoning: 01 is ahead because of fit with the operator, not by six points of quality. If most sessions turn out to be reading finished jobs, 02 is the better base.

---

## Conditions before building

**Before phase 1**
1. B3 and B4 are in the spec.
2. The owner confirms that coverage data exists, or accepts phase 1 without it.
3. Contract table completed with "exists, missing or unknown" (S-15).
4. Severity and "waiting" marks revised and tried in greyscale (S-9).
5. Contradictions removed: Hold column width, changed requests, queue row behaviour.

**Before phase 2**
6. B1, B2, B5 and B6 are in the spec, and Stop is in the phase plan.
7. The accident test also covers: a change followed by a press after the settle time, virtual clicks, double taps on Deny, two windows with opposite decisions, and a reply that arrives after the operator has moved on.
8. A 30-request run with planted wrong requests, to measure approving without reading.
9. Live job tried at 1280 by 720, 1024, 960, 320, and 400% zoom.

**Before the map (2c)**
10. The placement rule proven on recorded data with at least four levels and 300 items (S-7).

## Decisions only the owner can make

1. Which direction. A combination is possible: 01 for the job, the 02 reading structure for reviewers and reports.
2. How many approvals a typical job produces, and whether a controlled group review or a per-job automatic-run rule is acceptable.
3. Whether a changed request replaces the old one (recommended) or changes in place.
4. What a denial and an expiry do to the job, and whether expiry can be extended.
5. Whether content with unconfirmed redaction may ever be shown to the operator.
6. Whether an approved action can be delayed briefly so it can be taken back.
7. The real names of severity and risk levels, and which levels run automatically.
8. Whether reviewers may copy, download and export, and how they get access.
9. Whether the window is often used at half width, and whether desktop notifications are wanted.

## Not checked

- `design\project-brief.md` and everything else in the target, because of the read boundary.
- Any running interface, real fonts, the logo, real data, or a real screen reader.
- Bundle sizes, font sizes, React Flow behaviour, and licences. The director's figures are estimates, and so are my sums of them.
- The contrast tables of 01 (verified by the orchestrator).
- The source code behind the Lithic notes. I checked proposals against notes, not notes against repositories.
