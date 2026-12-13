# Critique, second pass: Direction 01, revision 2

Independent review by `design-critic`, 2026-12-12. I did not write the proposals.

**Read boundary (owner's instruction).** In `D:\Aiszxen` only `design\proposals\` was read. `design\project-brief.md` was not opened.

**Method.** Desk review. `decision.md` and the nine revised files were read again from disk. Nothing was built or run. Heights, keystrokes and sizes marked "estimate" are my arithmetic from the spec, not measurements.

**Tags.** **(a)** is a defect in revision 2. **(b)** is a change the owner's new answers require. Revision 2 was written before those answers, so (b) is not a fault of the director.

---

## Recommendation

**Approve with listed edits.**

- The structure is sound, and all six blockers were taken seriously. Nothing found here needs a new concept.
- **Phases 0 and 1** can be approved once edits E1 to E5 are in the spec.
- **The live and approval phase is not ready as written.** Grouped review was designed as an exception and is now the main path. Edits E6 to E19 must land, and a short check should follow, before 2b starts. Approving the spec now should not be read as approving that part unedited.

---

## The six earlier blockers

| # | Verdict | Evidence |
|---|---|---|
| **B1** Changed request | **Resolved** | `direction-01.md` S3, S4, 8.8: retired for good, new ID, must be opened, no timer. The owner confirmed that new IDs are native. One neighbouring case remains: M1. |
| **B2** Destination in the record | **Resolved** | `pages.md` 4 and `motion-spec.md` rows 6 to 8: every approval lands in Activity and beside its item. The crossing has an end point even if Activity is scrolled away. |
| **B3** Scope states | **Resolved** | `design-system.md` 4.4 to 4.6. "Out of scope" covers both cases, "not decided" is separate, the counts add up, and dashes have one meaning. This is now the strongest part of the spec. |
| **B4** Unconfirmed redaction | **Resolved** | Section 5: not sent to the browser, revealed one item at a time, recorded first, never for reviewers, withheld from exports. |
| **B5** Assistive technology | **Resolved on paper** for Approve and Deny | S5, 8.6, 8.7. Clicks without a press are accepted, focus moves at the press, the reply is only announced. Untested. Stop has no equivalent focus rules: M4. |
| **B6** Stop | **Partly** | The states are complete and honest. Open: the server rule for approvals during a stop (M3), focus and space (M4, M5), and the release rule (R5). |

### Sequences walked again

| Sequence | Result |
|---|---|
| Press during or after a replacement | Safe. Approve is gone in the same update and never returns. |
| Enter pressed twice on Approve | Safe. Focus is already on the outcome line, which does nothing. |
| Focus moves to "Sending", the reply comes late | Good. The operator can move on, and the result is announced. |
| Escape while sending | Good. The decision stays listed as not confirmed. |
| Hidden field revealed inside a request | **Weak.** New content arrives, and 800ms later Approve appears. M1. |
| Group member replaced while the confirmation is open | Safe. The confirmation closes and needs an operator action. The spoken message is wrong: M8. |
| Operator changes "Include" while the confirmation is open | **Not specified.** M8. |
| Stop refused | Clear, but leaves no other way to slow the job. R4 adds one. |
| Stop unanswered or disconnected | Honest wording. Approve stays off. |
| Approval and Stop sent at almost the same time, or from two windows | **Not covered by the contract.** M3. |
| Action node against item node | Told apart by size, word and bar. Not counted as items. Good. |

---

## New blockers

### R1 (b). The rules for steps and groups do not fit the real risk levels
**Where:** `direction-01.md` 8.4 and 8.5; `handoff.md`, assumptions and question 4.

The table names no levels and starts with "Runs automatically", which is empty by default. Two rules for grouping also disagree:

- 8.5 allows any level that needs **one** step.
- The handoff, which the owner answered, says only the **lowest** level that needs approval.

| Level | By default, under the handoff rule | Under 8.5 |
|---|---|---|
| passive | Can be grouped | Can be grouped |
| active_safe | **Cannot** | Only if it is given one step |
| active_noisy | **Cannot** | Only if it is given one step |
| intrusive, destructive | Cannot | Cannot |

**This is a real conflict with "grouping is essential".** If only passive can be grouped, every active_safe and active_noisy action is decided one at a time.

"Lowest approvable" also moves. If the operator lets passive run automatically, active_safe becomes the lowest and can suddenly be grouped. Safety limits must not shift because of a setting.

There is also a logical gap. The operator may let active_noisy run with no review at all, but may not review ten of them together.

**Fix:** tie steps and grouping to the five names, never to a relative position. My proposal is in the next section. The owner decides.

### R2 (a, made critical by the new answers). Grouped review saves almost nothing by keyboard
**Where:** `direction-01.md` 8.5 and 8.6; `design-system.md` 8, "Queue row" and "Grouped card".

1. **Tab stops.** Each member has a checkbox and an unfold button. With 20 members the operator passes 40 stops, then "Exact action" and Deny, before "Continue to approve". That makes about 49 key presses for the group, against 60 for 20 single approvals. `Shift+A` does not work for groups.
2. **One button.** The queue offers "‹n› identical. Review as a group" once, after the list. With several sets waiting, it is not clear which set it opens.
3. **The queue is flat.** With nothing automatic, dozens may wait. The live page shows two to four rows.
4. **Height.** See "The 960px layout". A full group is two to four bay heights of scrolling.

**Fix:**
- Show the queue by set on request: "‹action›, risk ‹level›, ‹n› identical. [Review group]" with single requests below. Sets never reorder by themselves.
- Put "Go to decision" directly after the group heading, or make the member list one Tab stop with arrows. This reduces the group to about 10 key presses.
- Show facts that are the same for all once, including the scope rule: "All in scope by ‹rule›". List only differences per member. A member then fits on one 28px line.
- Mark what stands out: another scope rule, an item that is new, an earlier failure on the same item.

### R3 (b, with an existing weakness). Risk cannot show five levels and looks like severity
**Where:** `design-system.md` 4.1 and 4.7; all wireframes with `══`.

Risk has one, two or three horizontal bars. There are five levels. The severity gauge is a stack of four horizontal cells filled from the bottom. Two bars and a gauge filled to two are the same idea in different colours, and in greyscale they are very close. The owner asked for distinct visual languages.

The words overlap as well. "Low", "medium" and "high" are both severity and confidence. A row that ends with a bare "high" is ambiguous.

**Fix, one form for each scale:**

| Scale | Form | Example |
|---|---|---|
| Severity of a result | Vertical gauge, rose, word. Unchanged. | gauge + "High" |
| Risk of an action | **No bars.** A square, outlined, neutral plate with the position as a numeral, then the name. The two levels that never run automatically get a 2px outline. | `[4]` intrusive, "4 of 5" on first use and for screen readers |
| Confidence of a result | **No mark.** The word, always with its label or under a column head | "Confidence high" |

Never place a severity gauge in the Hold column, and never place a risk plate on a result. Also note: the voice rule forbids the word "safe", and one level is called active_safe. Keep the owner's name, and add a fixed description beside it, so it is not read as a promise.

### R4 (b). There is no control or display for automatic running
**Where:** `pages.md` 9, Settings (nothing); `roadmap.md` (settings are in phase 3); `handoff.md` S-1 ("not adopted").

**What it must say and do:**

> **Automatic running in this job: Off.** You decide every action.
> Choices: Off. Up to passive. Up to active_safe. Up to active_noisy.
> Intrusive and destructive actions always need your decision.

| Point | Requirement |
|---|---|
| Home | Scope and settings, next to the scope rules. Also shown on the Start a job page. |
| Display | Always in the status line of Live job: "Automatic: off" or "Automatic: up to active_safe", as a link to the setting. Also in the job record, so a reviewer sees it. |
| Ceiling | Intrusive and destructive are a sentence, not disabled options that look as if they could be unlocked. The server enforces the ceiling. |
| Raising it | A confirmation that names what will run without asking. Never offered in the queue, and never suggested because the queue is long. |
| Lowering it | One action, available from Live job, in effect at once. Also offered when Stop is refused or not confirmed. |
| Waiting requests | **Never released by a change.** They still need a decision. The new setting applies to later requests only. |
| Never automatic | Out of scope, scope not decided, unknown risk, hidden content |
| State | Shown as changed only after the server confirms. While disconnected: "Last known". |
| Record | An Activity entry: who, when, from, to |
| New job | Starts at Off (proposal) |

Add a contract row for reading, changing and enforcing the setting. If the control is built later than 2b, 2b ships with "Automatic: off" shown and fixed. That is safe, because off is the default.

### R5 (b). The release rule for Stop must be rewritten
**Where:** `pages.md` 4 "Stop job"; `tech-and-budget.md` C16; `roadmap.md` 2b.

Three passages still allow approval without Stop: "If the backend does not report that a job can be stopped, the button is absent", the C16 fallback "No Stop button", and "or without the owner's written acceptance".

**Fix:**
- C16 fallback becomes "No approval in the interface". Delete the exception in the roadmap.
- Define "Stopped" in C16: no action is running, none will start, and the server has confirmed both.
- If a single job cannot be stopped, its requests cannot be approved here, and the page says why.
- Phase 2a may be **built** before Stop. Whether it may be **released** without Stop, as watching only, is the owner's decision.

### R6 (b). The Results page has no severity by confidence matrix
**Where:** `pages.md` 6, 1, 2 and 8.

Results are grouped by severity, with confidence as a column and a filter. That is a list, not a matrix.

**Fix:** a real table above the list. Rows: critical to info. Columns: confidence high, medium, low, then total. Each number is a link that filters the list, and the active cell is written out in words. A zero appears only under the coverage rules. Only the "critical" row label is a filled block, not its cells. At 320px four narrow number columns still fit.

Inside a severity group, sort by confidence, high first. Overview and Engagement should say how many of the critical and high results have high confidence. Otherwise an uncertain critical result is the loudest thing on the page without any hint. The report and the comparison need confidence as well, including changes of confidence.

---

## Proposed mapping of the five levels (for the owner to decide)

| Level | Steps, single | Group | Largest group | Can be automatic | `Shift+A` |
|---|---|---|---|---|---|
| **passive** | 1 | Yes | 20 | Yes, if enabled | Yes |
| **active_safe** | 1 | Yes | 20 | Yes, if enabled | Yes |
| **active_noisy** | 2 | Yes | **10** | Yes, if enabled | No |
| **intrusive** | 2 | **Never** | – | **Never** | No |
| **destructive** | 3, with typing | **Never** | – | **Never** | No |
| missing or unknown | 3, with typing | **Never** | – | **Never** | No |

- A group holds **one** level, one action type and the same parameters. This is stricter than "never above the stated level" and easier to read.
- Every group has a confirmation, so a group always takes 2 steps. For active_noisy that equals the single case, so no protection is lost.
- **Cautious alternative:** active_noisy cannot be grouped. The operator then decides it singly, or lets it run automatically, which is the less reviewed choice.
- The group button and the confirmation name the level: "Continue to approve these 8, risk passive".

### What it means for a busy job (estimate, invented example)

Assumption: 200 requests, of which 120 passive, 50 active_safe, 25 active_noisy, 4 intrusive, 1 destructive. Average groups: 12, 10 and about 6. Keyboard only. Key presses: single one-step 3, single two-step 9, destructive about 25 with typing, group as specified 2 × members + 9, group with "Go to decision" 10.

| Case | Decisions | Key presses |
|---|---|---|
| No groups | 200 | about 796 |
| Revision 2, only passive grouped | 90 | about 766 |
| Proposal, with R2 fixed | 24 | about 251 |

The keys are the smaller cost. All 200 items still have to be read. **The real volumes are still an open question, and they matter more than any other number here.**

### Is the group itself safe?

- **Frozen membership:** good. Created only by the operator, never grows, a changed member leaves, no timer.
- **Per-member results:** good. Judged and shown one by one.
- **Habit:** the main remaining risk. Every member is included by default, and the main path now consists of nearly identical cards. The reading test in 2b is the right answer. Give it a pass mark before testing. Compare "included by default" with "nothing included until the list has been seen to the end".

---

## Major issues

**M1 (a). Approve appears on a timer after a reveal.** `design-system.md` 5.2. The reply may take seconds. Then new text appears, the controls move down, and Approve appears after the settle time. It is not the old B1 case, because the operator asked for the content. Still, it is a timed enable on unread text. *Fix:* after a reveal, Approve appears only when the operator activates "Continue with this request", placed after the revealed content. Then the settle time runs.

**M2 (a). Requests could look identical although they are not.** C10 against C28. Previews and counts work on redacted data. If grouping did the same, two requests with different removed values would count as identical. *Fix:* the server compares the original values and never reveals them. If a group contains redacted parameters, say: "Contains removed values. The server reports them as the same."

**M3 (a). The server is not required to refuse approvals during a stop.** C2 lists retired, expired, decided and out of scope. S16 works only in the browser window that pressed Stop. *Fix:* add "or if the job is stopping or stopped" to C2, and "Stop wins over an approval that has not started" to C17.

**M4 (a). Focus for Stop is undefined after the first step.** `pages.md` 4. *Fix:* "Keep running" and Escape return to "Stop job". "Stop job" in the panel moves focus at once to a status line that then changes in place. Same model as 8.6. Add these rows to the table there.

**M5 (a). The Stop panel and the disconnected band have no space.** `pages.md` 4. See the layout section. *Fix:* both live in one reserved band across the full width, and the header shows only a short state word.

**M6 (a). `Shift+A` goes around "controls come after the facts".** 8.3 and S6. Focus starts on the heading, so a request taller than the bay can be approved with facts below the edge, and with "Exact action" folded. *Fix:* if part of the request has not been in view, the first `Shift+A` scrolls to the controls and says so. Show the exact action unfolded by default for active_noisy and above.

**M7 (b). Default text assumes automatic steps.** Change these places:

| Place | Now | Needed while automatic is off |
|---|---|---|
| Bay empty, `design-system.md` 8 and `pages.md` 4 | "Approved actions and automatic steps appear in Activity." | "Nothing is waiting for you. You decide every action in this job." |
| Activity empty | "Approved actions and automatic steps will appear here." | "No actions yet. Actions you approve will appear here." |
| Disconnected, 8.9 | "automatic steps may still run" | Only if automatic is on. Otherwise: "Actions already approved may still run." |
| Wireframes, lane and Activity | Automatic first | Show the default without it |
| Graph lane, place 1 | Reserved for automatic steps | Use places in order of arrival, so one is not always empty |
| Settings, "step mapping" | Placeholder tiers | The five levels with their steps |

**M8 (a). Gaps in the group flow.** Changing "Include" during the confirmation is not specified: it should close the confirmation. 8.7 has no message for a changed member; the existing one says "This request was replaced". 8.5 does not say whether denying a group also needs the confirmation.

**M9 (a). The graph shows little at 960px.** Not a fault in the arithmetic, but in what it means. With an 80px pitch, the pane shows two to three rows and about two columns at full size (estimate). Below 60% zoom, names and severity vanish, and at 60% a 12px label is about 7px high. *Fix:* keep scope and waiting marks visible at every zoom, and state plainly that at this width the graph gives an overview and the outline gives the detail. Let outline be the default there if the owner agrees.

---

## The 960px layout

**The arithmetic is correct.** Widths: 878, 838, 630 and 638px. Heights in the table add up at 900, 720, 600 and 480, and so do the log lines and the 69 characters. The order of giving way is clear.

**What the table leaves out (estimates):**

| Case | Needed | Available at 960 × 600 |
|---|---|---|
| 20 members as specified | About 68px each in 288px of text width, plus shared facts: around 1,600px | About 400px of bay: four screens |
| The same at 1280 × 720 | About 48px each: around 1,250px | About 500px: two and a half screens |
| 20 members, one line each (R2) | About 560px, plus facts | Two screens |
| Three-step confirmation | About 200px | Fits. It scrolls into view and the facts scroll away, which is acceptable. |
| Disconnected band | The full sentence is about 800px wide | 638px. It **always** wraps at this width and covers the graph's toolbar. Focus can then be hidden behind it (WCAG 2.4.11). |
| Stop panel | About 100px | Not in the table. It pushes graph, log and the bay down, or breaks their minimum heights. |

**Fixes:** collapse the waiting list to one line while a group is open. Shorten the band: "Not connected since ‹time›. The job may still be running." with details on request. Let it run across the full width. Open the Stop panel over the record only, so the bay never moves.

**900 to 1023px:** works. At 900 the record is 578px.

**200% zoom:** a 1920 × 1080 screen gives about 960 × 455 CSS pixels after the browser's own bars. That is **below** the 480px limit, so the page scrolls and the three parts are not visible together. The spec calls this strong zoom, but it is an ordinary case. It is acceptable for WCAG. The owner should know that condition 8 does not hold there.

**Reflow at 320px and 400%:** one column, nothing fixed, the graph only on request. Fine on paper. The group card needs its one-line form there too.

---

## Size of the live page (all estimates)

| Measure | Saves, upper estimate |
|---|---|
| Set a limit of 8KB for the router | 12KB |
| Use the browser's own dialog and popover, and own code for the arrow keys, instead of Radix. Approval, Stop and Reveal do not use overlays anyway. | 15KB |
| One small shared list routine for log and tables | 4KB |
| New: matrix, automatic control, sets in the queue | adds 8KB |
| **Result with the graph library** | **about 224KB** |
| Own pan, zoom and drawing instead of the graph library. Placement and keyboard are our own code already. | a further 45KB, **about 180KB** |

**Target:** keep 250KB as the hard limit, plan for **225KB or less**, and raise an alarm at 235KB. Measure the graph library alone in phase 0. Before 2c, compare it with a small own version on the same recorded job, and choose by size and speed. Load the outline first and the graph after it, so the first usable live view stays near 150KB. The same measures bring the long-list route from 147KB to about 120KB.

Replacing Radix also removes the open question about live regions behind its dialogs. It means more own code to test, so decide it in phase 0.

---

## Minor issues

| # | Tag | Where | Issue and fix |
|---|---|---|---|
| n1 | (b) | `design-tokens.json` | Names `sev-1` to `sev-5` run from high to low, the owner's scale from low to high. Use `sev-critical` to `sev-info`. Values stay. |
| n2 | (b) | `pages.md` 1 | Three severity columns drawn, five needed |
| n3 | (b) | C1; `direction-01.md` 17 | New IDs are confirmed. Still unknown: the links in both directions, the changed fields, and the event that retires the old request. Update the risk row. |
| n4 | (a) | `direction-01.md` S16, 8.9; `design-system.md` 8 | S16 turns off Approve. The other two also turn off Deny. Pick one. Suggestion: Deny stays available while a stop is not confirmed and the server answers. |
| n5 | (a) | `direction-01.md` 5 | In document mode decisions stand **right** of the rust line, although right means "held". Use a neutral rule there, or state the exception. On Reports the operator would also see two rust lines. |
| n6 | (a) | `pages.md` 5; tokens | The widths of list and bay on the Approval queue page are not given. The table in section 5 says the Hold column is 384px. |
| n7 | (a) | `roadmap.md` phase 0 | C28 and C29 also block phase 1 but are missing from the list to settle. |
| n8 | (a) | C9, C26 | A reveal records a name in 1b. The identity requirement is listed for 2b. Move it to 1b. |
| n9 | (a) | S8 | With scrolling content, "never shares a screen position" cannot be guaranteed. State it as a time rule: a newly shown decision control always settles first. |
| n10 | (a) | 8.3 "Where: the item" | Actions on several items, or on none, have no rule for scope and typing. Show every item with its scope. One item out of scope means no Approve. |
| n11 | (b) | `design-system.md` 4.8 | By default every action is approved, so the rust bar is on all of them. Fine, but it no longer distinguishes. Check it in the greyscale test. |

---

## Earlier S and N items

**Resolved:** S-2, S-3, S-4, S-8, S-10, S-11, S-13, S-15, and N1 to N12.

**Not really resolved:**

| # | Why |
|---|---|
| S-1 Volume | Open again: R1, R2 |
| S-6 Small widths | Mostly. Band, Stop panel and group height are missing. |
| S-9 Severity against other marks | "Waiting" is solved. Risk was not looked at: R3. |
| S-14 Budgets | The sums are now honest, the headroom is not there |

**Waiting for a test, correctly marked:** S-5 (sound), S-7 (placement on recorded data), S-12 (greyscale).

**Citations.** The four corrections are accurate and unusually frank. I found no new citation that says more than its note. The owner has accepted the "original / no source" entries.

---

## Edits required

### Before phase 1

| # | Edit | From |
|---|---|---|
| E1 | Severity by confidence matrix on Results. Confidence on Overview, Engagement, Reports and Compare. | R6 |
| E2 | Confidence always labelled, without a mark | R3 |
| E3 | The five severity names in spec, tokens and Overview | n1, n2 |
| E4 | C28 and C29 on the phase 0 list, identity before 1b | n7, n8 |
| E5 | A neutral rule in the document margin, or a stated exception | n5 |

### Before the live and approval phase

| # | Edit | From |
|---|---|---|
| E6 | Steps and groups by the five names, as decided by the owner | R1 |
| E7 | Group flow: sets in the queue, direct route to the decision, one-line members, differences marked | R2, M8 |
| E8 | A new mark for risk, without bars, for five levels | R3 |
| E9 | The automatic-running setting, its display and its contract row | R4 |
| E10 | Default texts without automatic steps | M7 |
| E11 | Stop as a condition for approval, "Stopped" defined | R5 |
| E12 | Server refuses approvals during a stop | M3 |
| E13 | Focus rules for Stop | M4 |
| E14 | One reserved band for connection and Stop. Height table completed. | M5 |
| E15 | Continue by hand after a reveal | M1 |
| E16 | Identity of grouped requests judged on original values | M2 |
| E17 | `Shift+A` and unseen facts | M6 |
| E18 | Size plan of 225KB, graph comparison before 2c | Size |
| E19 | Remaining points: n3, n4, n6, n9, n10, n11, and M9 before 2c | |

## Decisions only the owner can make

1. The mapping table: steps for each level, and above all **whether active_noisy can be grouped**, and up to how many.
2. Whether automatic running is set per job (recommended) or per engagement, and whether it returns to off for each new job.
3. Whether the watching part (2a) may be released before Stop exists.
4. How many requests a typical and a large job produce, and how many are identical.
5. The pass mark for the reading test, and whether members start included.
6. Whether the risk names are shown exactly as written, with a description beside them.
7. Whether outline may be the default view at about 960px.
8. Still open from before: expiry, the effect of a denial, take-back, reviewer copy and export.

## Not checked

- The real brief, the backend, the logo, and any running interface
- Screen readers, real fonts, real data
- Bundle sizes. All figures rest on the director's estimates and mine.
- The 164 contrast ratios and the token file, which the orchestrator verified. I rely on no new colour pair.
- Directions 02 and 03 and `comparison.md`, which are kept as records
- Lithic notes were not opened again. The citation check uses my reading from the first pass.
