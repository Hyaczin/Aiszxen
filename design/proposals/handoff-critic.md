# Handoff: design-critic · Aiszxen Engagement Dashboard, CRITIQUE · 2026-12-12

- **Status:** REVIEW_REQUIRED
- **Objective:** independent critique of the three directions and of the recommendation
- **Confidence:** medium. High on contradictions between files, contrast and citations. Lower on behaviour at volume, map scaling and assistive technology, which need a prototype.

## Done

- Reviewed all three directions, with the approval flow walked through nine sequences
- Recalculated the 72 contrast ratios in Directions 02 and 03 by hand: all match
- Compared 26 traceability rows with the notes: 22 supported, 3 partly, 1 not supported
- Scored the directions separately from the director: 70, 69 and 62 (director: 84, 78 and 68)

## Files created or changed

- `D:\Aiszxen\design\proposals\critique.md` (new)
- `D:\Aiszxen\design\proposals\handoff-critic.md` (new, so that the director's `handoff.md` is kept)

No director file and nothing in Lithic was changed. No implementation code was written.

## Key findings

- **Recommendation stands: 01, with conditions.** It fits the primary user best. The lead over 02 is small.
- **Six blockers in 01:**
  1. B1: changed requests have two conflicting models, and one re-arms Approve on a timer.
  2. B2: the Live job record has no place for approved or automatic steps, so the signature idea fails there.
  3. B3: items no rule covers, and unknown scope, have no state.
  4. B4: content with unconfirmed redaction is still shown.
  5. B5: press rule and focus timing are unreliable with a screen reader.
  6. B6: Stop job is missing from the contract and the roadmap.
- **What holds up:** arriving requests never enter the bay, "unconfirmed" is never shown as approved, and "not checked" is kept apart from "checked, nothing found".

## Evidence (what was actually read or run)

**Read boundary, set by the owner:** in `D:\Aiszxen` only `design\proposals\` was read or listed. `design\project-brief.md` was not opened. The brief summary in the task replaced it.

**Read in the target:** all 12 files in `design\proposals\`.

**Read in Lithic:** `INDEX.md`, the handoff template, both retros, `anti-patterns.md`, the ID, file and confidence fields of `pattern-catalog.json`, and 22 notes: `a11y-press-keyboard-parity`, `a11y-overlay-focus-management`, `a11y-roving-focus-typeahead`, `a11y-canvas-3d-content`, `ux-exit-presence`, `ux-overlay-dismissal-layers`, `compare-layout-animation`, `compare-reduced-motion`, `compare-overlay-primitives`, `compare-frame-loop`, `design-motion-tokens`, `design-theme-tokens`, `typography-typeface-selection-and-pairing`, `typography-opentype-features-axes`, `layout-page-shells`, `layout-intrinsic-grids`, `layout-component-recipes`, `ui-anchored-positioning`, `motion-rolling-digit-counter`, `motion-velocity-preserving-interruption`, `creative-render-on-demand`, `creative-canvas-resize-dpr`.

**Run:** nothing. No build, browser, script or screen reader.

## Assumptions

- The orchestrator's check of Direction 01's contrast and of the pattern IDs is correct.
- The brief summary is complete for design purposes.

## Limitations / not covered

- Layout figures are arithmetic from the stated widths, not renders.
- Screen-reader key behaviour comes from general knowledge and needs testing.
- JS and font sizes were added up from the director's estimates, not measured.
- Notes were not checked against their source repositories.

## Open questions for the user

The full list is in `critique.md`, "Decisions only the owner can make". The most urgent:

1. Which direction?
2. How many approvals does a typical job produce, and is a controlled group review acceptable?
3. Does a changed request replace the old one?
4. May content with unconfirmed redaction ever be shown?
5. Does the backend have coverage data for phase 1?

## Recommended next step

The owner picks a direction. If it is 01, the director revises the spec for B1 to B6 and completes the backend contract. No implementation before that.
