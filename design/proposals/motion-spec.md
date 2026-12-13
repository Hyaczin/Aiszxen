# Motion spec: Direction 01, Hold Line

Revision 3. Target: 85% calm, 15% motion. Motion appears only when a job changes state or the operator acts. Nothing loops.

Durations and curves use Carbon's bands (`design-motion-tokens`): 70, 110, 150, 240, 400ms. `crossing` is Carbon's expressive standard curve, used once.

There is **no motion library**. Everything is CSS, apart from row 6, which uses the browser's own animation API, and row 13, which uses the graph library's view call.

## Table

| # | Element | Job it does | Trigger | Properties, from → to | Duration | Delay | Easing | Implementation | Mobile | Reduced motion |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Queue row and its amber mark arrive | Feedback: something is waiting | Request event | opacity 0 → 1, at the end of the list | 110ms | 0 | entrance | CSS keyframes | Same | Same fade |
| 2 | Waiting count | Feedback | Count changes | None, the number is replaced | 0 | 0 | none | Text, tabular figures | Same | Same |
| 3 | Bay fills | Orientation | Operator opens a request or group | Content opacity 0 → 1. Settle time starts after it. | 110ms | 0 | entrance | CSS | Page change, no motion | Instant |
| 4 | Deny and Approve become available | Feedback: settle time is over | End of settle time, which only ever starts after an action of the operator | Label colour `text-3` → `text` | 110ms | 0 | standard | CSS transition | Same | Instant |
| 5 | Confirmation and Reveal panels | Relationship: continues this control | Operator action | opacity 0 → 1. The panel opens below its control, so nothing above moves. | 110ms | 0 | entrance | CSS | Same | Instant |
| 6 | **Approved summary crosses the line** | Relationship: proposed becomes recorded | Server has recorded the approval | A copy of one line: translate from the bay to its entry in Activity, opacity 1 → 0 at the end. The outcome line stays still. | 240ms | 0 | crossing | Browser animation API, copy in a top layer, `aria-hidden`, removed at the end | None. Row 7 only. | None. Row 7 only. |
| 7 | **Entry lands in Activity** | Feedback: where it went | With row 6, or on an automatic step | Entry and rust mark, opacity 0 → 1 | 150ms | 90ms after row 6 starts, otherwise 0 | entrance | CSS | Same, no delay | 110ms fade, no delay |
| 8 | **Action node appears** | Relationship: what it acts on | With row 7. If automatic running is on, also the first automatic step on an item. | opacity 0 → 1, in its reserved lane | 150ms | 0 | entrance | CSS | In the outline: none, "‹n› new" | 110ms fade |
| 9 | Action count or status changes | Feedback | Status event | Old and new word crossfade. A count is replaced without motion. | 110ms | 0 | standard | CSS | Same | Instant |
| 10 | Item node and its connection appear | Feedback: discovery | Batch insert | opacity 0 → 1, in place. **At most one fade a second.** Batches in between appear at once. | 150ms | 0 | entrance | CSS class | Not loaded by default | Instant |
| 11 | Large batch, over 20 nodes | Pace: avoid a flood | Batch insert | None. Edge marker count changes. | 0 | 0 | none | none | Same | Same |
| 12 | Denied, expired or replaced | Feedback: it stayed on this side | Server reply or event | Status line opacity 0 → 1. Controls are removed at once, without motion. | 110ms | 0 | entrance | CSS | Same | Same fade |
| 13 | View moves to a node | Orientation | Operator selects a marker, "Show on graph", Fit | Pan and zoom | 240ms | 0 | standard | Graph library. Any input cancels it. | Same | Instant |
| 14 | Tidy layout | Orientation: follow what moved | Operator presses Tidy | Node translate, old → new | 400ms | 0 | standard | CSS, up to 150 visible nodes, otherwise instant | Instant | Instant |
| 15 | Stage, job, scope or automatic running changes | Feedback | Status event | Mark and word crossfade. Includes "Automatic: ‹state›". | 110ms | 0 | standard | CSS | Same | Instant |
| 16 | Log lines | Reading must not be disturbed | Line batch | None | 0 | 0 | none | none | Same | Same |
| 17 | "‹n› new" buttons | Feedback: something waits outside the view | New rows while paused or in the outline | opacity 0 → 1 | 110ms | 0 | entrance | CSS | Same | Instant |
| 18 | Text in the reserved band: connection, stop question, stopping, stopped | Feedback: high importance | Server event, stream lost or restored, operator asks to stop | New text, opacity 0 → 1. The old text is removed at once. The band's size never changes. | 110ms | 0 | entrance | CSS | Same | Instant |
| 19 | Outline branch, group member, exact action | Orientation | Operator opens it | Rows opacity 0 → 1. Height is not animated. | 110ms | 0 | entrance | CSS | Same | Instant |
| 20 | Revealed content | Feedback: the state changed on purpose | Server has recorded the reveal and sent the content | Frame and heading, opacity 0 → 1. Hiding is instant. | 110ms | 0 | entrance | CSS | Same | Instant |
| 21 | Dialog (unsaved settings only) | Orientation | Operator action | In: opacity, translateY 8px → 0. Out: opacity. | 150ms in, 110ms out | 0 | entrance / exit | Browser's own dialog, CSS. It closes when the exit has ended. | Same | Fade, 110ms |
| 22 | Menu, tooltip, help | Relationship to its control | Operator action | opacity 0 → 1 | 110ms | 0 | entrance | Browser's own popover, after it is positioned | Same | Same fade |
| 23 | Buttons and rows, hover and press | Feedback | Pointer or key | Background colour | 70ms | 0 | standard | CSS, hover only under `(hover: hover)` | Press only | Same |

The document mode uses rows 19, 21, 22 and 23 only.

## Rules

1. **Only the server's answer starts the crossing.** Never the press.
2. **The crossing always has a destination.** If Activity is scrolled away or paused, the copy goes to the Activity head, where "‹n› new" counts up. If the operator has left the Live job page, there is no crossing.
3. **The graph is not the destination of the crossing,** because the node may be outside the view. Rows 7 and 8 start together, so the link is visible when both are in view.
4. **A group crosses as one line,** "‹n› approved", and only if at least one member was approved.
5. **Automatic steps never cross.** They were never held. They use rows 7 and 8 without a delay.
6. **Nothing moves under the operator.** Queue rows are not animated when others leave. A decided or retired row stays as a still, inactive line until pointer and focus have left the queue. Then it is removed without motion.
7. **No pulsing.** Running, waiting and stopping are still marks.
8. **Hidden tab:** events are applied without animation, and nothing is replayed on return.
9. **Several approvals in a row:** a running crossing is finished at once when the next one starts.
10. **No animation decides when something may be pressed.** The settle time is a timer of its own and starts when the content is fully visible. It never brings Approve back (`direction-01.md`, S17).
11. **A group does not animate its members.** "Go to decision" scrolls at once, without motion, so the jump is never mistaken for reading.
12. **Nothing in the bay moves when a job starts stopping.** The status line replaces the control row at the same height.

## Reduced motion

One preference, read live and consulted when each animation starts. All movement is removed. The fades listed above stay, because they help to notice a change. The app can force reduced motion on, never off.

Without the crossing, the same information is in the outcome line, in the announcement, and in the new Activity entry.

## Rejected

- Rolling digits for counts. `motion-rolling-digit-counter` would in fact recommend them for small, frequent steps such as live counts. We keep plain figures because moving digits compete with the decision. **This is our own judgement.**
- Moving queue rows up to close a gap: it was in the first version. The queue is a live list that someone is reading.
- A shrinking ring for time left, and a progress bar for stopping: neither is based on a fact the interface has.
- Drawing connections from end to end.
- Motion in the severity by confidence matrix. It is a table to be read.
