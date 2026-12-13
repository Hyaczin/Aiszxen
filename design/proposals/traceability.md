# Traceability

Revision 3, for Direction 01. Each decision points to the Lithic note behind it, or says **original / no source**. Every note cited as support was opened and read, in this or an earlier revision. The anti-patterns note has no catalog ID, so its entries are cited by number. The owner has accepted the "original / no source" entries.

## Decisions of revision 3

| Decision | Source | What the source supports, and what it does not |
|---|---|---|
| Steps, groups and automatic running by the five risk names | Owner's decision, round 2 (`decision.md`), from a proposal in `critique-r2.md` | No Lithic note. **Original / no source.** |
| Groups always confirm. Denying a group confirms too. | The first part follows the critic. The second is ours. | **Original / no source** |
| **Contract A:** identity on true values, random set ID, look-alike mark | Owner's decision, critic's M2. Set ID, refusal of mixed lists and the trade-off are worked out here. | **Original / no source** |
| **Contract B:** "stop accepted" as the decisive event, stop wins | Owner's decision, critic's M3. One numbered order is ours. | **Original / no source** |
| **Contract C:** "Continue with this request", recorded by the server | Owner's decision, critic's M1. The server record is ours. | **Original / no source** |
| Approve never comes back on a timer, also after reconnect and a refused stop (S17) | Extension of the owner's rule | **Original / no source** |
| Risk plate with word and number, confidence without a mark | Critic's R3. The word inside the plate follows the owner's decision. | **Original / no source.** Contrast thresholds from `design-theme-tokens`. |
| Severity by confidence matrix | Owner's answer, critic's R6 | **Original / no source.** Lithic has no coverage of dense tables. |
| Automatic running: ceiling, job setting, what happens when lowered | Owner's decision, critic's R4. Details of lowering are ours. | **Original / no source** |
| "Go to decision", native boxes and buttons, no composite role | Critic's R2 | `a11y-press-keyboard-parity` supports native buttons. The flow is original. |
| Reserved band, three panes, new heights | Critic's M5. Placing it in one 44px row is ours. | **Original / no source** |
| Focus after Stop | Critic's M4 | Same model as B5 below |
| `o` for the outline | Owner's decision. The letter is ours. | **Original / no source** |
| Browser's own dialog instead of Radix | `a11y-overlay-focus-management`, `compare-overlay-primitives` | The first prefers the native dialog where nothing nests. The second says it "may be enough" for one modal on a **marketing site**. This is an application, so it must be tested. |
| A modal dialog makes live regions inert, so live pages have none | `a11y-overlay-focus-management` | The note says this of `inert` in React Aria: what must stay usable has to be opted out. Carrying it over to the native dialog is our reading. |
| Neutral rule in the document | Critic's n5 | **Original / no source** |
| Size plan, alarm, comparison of graph options | Critic's estimates and ours | **Original / no source** |
| One release for live view, approval and Stop | Owner's decision | No source needed |

## Decisions of revision 2

| Decision | Source | What the note supports, and what it does not |
|---|---|---|
| **A.** Document layout for reviewers and Reports | `direction-02.md`, by owner's decision | The idea comes from 02, not from a Lithic note |
| A. Page scroll, sticky contents, landmarks | `layout-page-shells` | Sticky sidebar recipe. The document form itself is original. |
| A. Entries as an ordered list, the rule hidden from assistive technology | `layout-component-recipes` | Timelines are ordered lists |
| A. Text size 16 / 26, 72 characters | **Original / no source** | Lithic has no type scale or measure guidance |
| **B1.** Immutable requests, retired and replaced | **Original / no source** | Recommended by the critic |
| **B2.** Activity stream, action nodes, lanes, folding of automatic steps | **Original / no source** | No coverage of node graphs |
| B2. No movement in lists that are being read | `compare-layout-animation` | Names live-updating feeds as a case to avoid |
| B2. Crossing with the browser's animation API, removed at the end | `compare-layout-animation`, anti-patterns 3 | Both: use it, then cancel so nothing lingers. The crossing itself is original. |
| B2. Reduced-motion version keeps fades | `compare-reduced-motion` | Recommended policy |
| **B3.** Three scope states, undecided, finer facts, counts | **Original / no source** | |
| B3. Scope tokens as names for roles, checked on each surface | `design-theme-tokens` | Role names and contrast thresholds. Not the states. |
| **B4.** Hidden content, reveal with a record, effect on copy and export | **Original / no source** | |
| Class derived from the source: masked is shown, raw is hidden | Owner's decision, round 3 | **Original / no source** in Lithic |
| **B5.** Clicks without a press begin are accepted | `a11y-press-keyboard-parity` | Describes virtual clicks, `press` on the click event, and `Enter` on key down |
| B5. Focus goes to headings and sentences, not buttons | `a11y-overlay-focus-management` | Says so for read-first dialogs. The bay is not a dialog. |
| B5. A server reply never moves focus | `a11y-overlay-focus-management` | By analogy only: focus is not returned if the user has moved it deliberately |
| B5. Native buttons, `aria-disabled`, messages, two live regions | `a11y-press-keyboard-parity` for native buttons | Message policy and `aria-disabled` are **original / no source** |
| **B6.** Stop states, winding down, no approval after Stop | **Original / no source** | |
| **C1.** Frozen groups, limits, partial results | **Original / no source** | |
| C1. Unfolding members | `a11y-press-keyboard-parity` (native buttons) | `aria-expanded` is common practice, in Lithic only for other components |
| **C2.** Three panes at 960px, heights, order of giving way | **Original / no source** | `layout-page-shells` advises against nested scrolling. This is a deviation, see below. |
| **C3.** Quieter waiting mark, new severity values | **Original / no source** | Contrast thresholds from `design-theme-tokens` |
| Motion library dropped | **Original / no source** | Follows from the budget |

## Decisions kept from the first version

| Decision | Source | Limits |
|---|---|---|
| Repeated key events ignored | `a11y-press-keyboard-parity` | Link to a request ID is original |
| Queue as one Tab stop with arrows, Home, End | `a11y-roving-focus-typeahead` | Behaviour when a row is retired is original |
| Live regions must not be blocked by a dialog | `a11y-overlay-focus-management`, `compare-overlay-primitives` | Solved in revision 3 by having no modal dialog on live pages |
| Announce on entry | `ux-exit-presence` | None |
| Escape: top layer only, not during composition | `ux-overlay-dismissal-layers`, anti-patterns 41 | None |
| Dialogs with unsaved input ignore outside presses | `ux-overlay-dismissal-layers` | None |
| The dialog closes only after its exit has ended | `ux-exit-presence`, `compare-overlay-primitives` | The second names a CSS exit for the native dialog. Applies again to Radix if phase 0 reverses the choice (anti-patterns 38). |
| Menus animate after positioning | `ui-anchored-positioning`, anti-patterns 43 | None |
| Duration bands and curves | `design-motion-tokens` | Choice for each element is ours |
| Every pair checked in both themes | `design-theme-tokens` | The palette is original |
| Preference for reduced motion read live | `compare-reduced-motion`, anti-patterns 7 | None |
| Idle when nothing changes, no replay after a hidden tab | `compare-frame-loop`, anti-patterns 8, 9 | None |
| No looping marks | Anti-patterns 24 | We go further than the note |
| Plex Sans and Mono, weight 450 exists, tabular figures | `typography-typeface-selection-and-pairing` | That 450 reads better on dark is **original / no source** |
| Slashed zero, features kept in subsets | `typography-opentype-features-axes` | To be verified in Plex |
| Sticky heads on cells, offsets, logical properties | `layout-page-shells`, anti-patterns 49, 50 | None |
| Framed inputs with visible labels | `layout-component-recipes` | None |

## Citations corrected after the critique

| Decision | Was | Now |
|---|---|---|
| Plain figures for counts | Not supported: `motion-rolling-digit-counter` was said to recommend plain text | The note recommends rolling digits for small, frequent steps. **Our own judgement, against the note.** |
| No hold-to-approve | Partial | The note supports that virtual clicks have no duration. It also gives a touch fallback. The conclusion is **our own judgement**. |
| Focus never falls to the page body | Partial: "both libraries" | `a11y-overlay-focus-management` describes handling of a removed, focused node for **Radix only**, inside a trap. The rule for the queue and bay is original. |
| Layout motion for queue rows | Partial, and against the row before it | **Removed.** `compare-layout-animation` now supports having no such motion. |

Also corrected: the claim about weight 450 on dark. The partial citation the critic found in Direction 03 is left as it is, because that file is a record and was not chosen.

## Original, no source in Lithic

The line as a layout. The bay that only the operator fills. Settle time. Steps by risk level. Rules S1 to S19 and contracts A to C, apart from the parts listed above. Not-confirmed state. Undo. Announcement policy. Gauge and severity ramp. Risk plate. Matrix. Graph placement. Log behaviour. Comparison wording. Voice.

These are the riskiest parts of the design, and they have no evidence behind them except reasoning and the critique. The tests in `roadmap.md` are meant to supply it. The owner has asked to consider a retro note after shipping.

## Gaps in Lithic

Confirmed by a search of `knowledge/` in the first version:

1. Node graphs: placement, stability, keyboard models
2. Streaming logs
3. Virtual lists and their accessibility
4. Server-sent events and reconnecting
5. Live-region policy
6. Confirmation patterns for consequential actions, including groups and stopping
7. Dense tables and tree tables
8. Severity and status colour systems
9. Type scales
10. Font subsetting and size budgets

Not searched for separately, and not seen in the notes read: showing and recording access to sensitive content, and multi-pane layouts with a defined order of giving way.

## From the retros

| Lesson | Where it was used |
|---|---|
| Open every cited note (Astheno) | Done. The critic still found one citation that did not say what was claimed. |
| Generate the contrast matrix with a script (both) | The orchestrator runs it. New rows are marked until then. |
| Budgets from what the features need (INEX) | Budget rebuilt from its parts, with a plan below the limit |
| Test faces with real strings, try 320px (INEX) | Roadmap |
| An unfamiliar control must not be the only route (INEX) | Outline equals the graph |

## Deviations

- **Nested scrolling** in the live job, against the general advice of `layout-page-shells`. Panes are focusable and labelled, as the note requires. Below 484px height the page scrolls instead.
- **No Radix,** although the brief asks for it where it helps. To be confirmed in phase 0.
- **Reduced motion:** the app can force it on, never off.
