# Direction 02: The Register

**One idea:** a job is a document that writes itself. Every stage, item, result and decision is a numbered entry in one continuous register. Consequential entries stay blank until the operator signs them.

Complexity: low to medium.

## 1. Concept

Laboratory notebooks and ship's logs earn trust because they are sequential, numbered and signed. The Register borrows that structure. The live job and the finished record are the same page, at different times. A reviewer reads exactly what the operator saw.

The job page is one column of entries, with a margin for numbers, times and signatures. There is no dashboard.

## 2. Rationale

- Evidence-first is literal: each result is an entry, with its evidence directly below.
- It is the most natural home for the reviewer, and for reports, which are the register with a filter applied.
- It is the lightest and the most accessible by construction, because it is a document.

## 3. Palette

Cool ink and paper. Colour is almost absent, so the few uses are easy to see.

| Role | Dark | Light |
|---|---|---|
| Page / raised | `#11151a` / `#1b2129` | `#ffffff` / `#eef1f4` |
| Text / secondary | `#e9edf1` / `#a9b3be` | `#161b21` / `#4a5561` |
| Control border | `#74808d` | `#717d89` |
| Signature ink (rust) | `#d18a67`, or `#8c4f33` as a fill | `#8c4f33` |
| Unsigned entry (amber) | `#f59e0b` | `#f59e0b` as a fill with dark text |
| Link and focus (steel blue) | `#7fb0d9` | `#2a618f` |
| Running (cyan) | `#05a5c4` | `#00667b` |
| Severity ink, one colour | `#ff8fab` | `#a3123f` |

Severity is a word, a gauge and a position in the margin. Only the gauge is coloured.

### Contrast, hand-calculated (WCAG 2.x). Not checked with a tool.

| Dark theme | on `#11151a` | on `#1b2129` | Need |
|---|---|---|---|
| Text `#e9edf1` | 15.57 | 13.77 | 4.5 |
| Secondary `#a9b3be` | 8.62 | 7.62 | 4.5 |
| Control border `#74808d` | 4.55 | 4.02 | 3 |
| Link `#7fb0d9` | 7.95 | 7.03 | 4.5 |
| Rust lifted `#d18a67` | 6.58 | 5.82 | 4.5 |
| Rust raw `#8c4f33` | **2.86 fail** | **2.53 fail** | Fill only. Light text on it: 5.44 |
| Amber `#f59e0b` | 8.53 | 7.54 | 4.5 |
| Cyan `#05a5c4` | 6.27 | 5.54 | 4.5 |
| Severity `#ff8fab` | 8.52 | 7.54 | 4.5 |

| Light theme | on `#ffffff` | on `#eef1f4` | Need |
|---|---|---|---|
| Text `#161b21` | 17.31 | 15.27 | 4.5 |
| Secondary `#4a5561` | 7.60 | 6.70 | 4.5 |
| Control border `#717d89` | 4.20 | 3.71 | 3 |
| Link `#2a618f` | 6.55 | 5.78 | 4.5 |
| Rust `#8c4f33` | 6.40 | 5.65 | 4.5 |
| Amber `#f59e0b` | **2.15 fail** | **1.89 fail** | Fill only. Dark text on it: 8.06 |
| Cyan dark `#00667b` | 6.59 | 5.81 | 4.5 |
| Severity `#a3123f` | 7.73 | 6.82 | 4.5 |

## 4. Type system

**Literata** (variable serif with optical sizes, italic, small caps) for entry text and headings. **Commit Mono** for identifiers, evidence and the log. Entry numbers hang in the margin as tabular figures. Literata's figures are proportional by default, so tables set `tabular-nums` and the feature must survive subsetting.

Scale: 13 / 15 / 17 (reading) / 22 / 32. It is larger and slower than the other two directions, on purpose.

## 5. Layout and grid

- One reading column of up to 72 characters, a 96px number margin at the start, and a 240px signature margin at the end.
- Evidence may use the full width below its entry.
- The page scrolls. There are no nested panes. This follows `layout-page-shells` more closely than the other two.

## 6. Navigation

A sticky contents list generated from the register: stages, then results by severity, then decisions. A command line at the top filters entries by stage, item, state or number, and entry numbers are stable links. The nine pages are nine filters or front-matter sheets of the same document.

## 7. Hero concept

The title page of the job: name, scope sentence, coverage sentence, unsigned entries. Set like the first page of a report.

## 8. Approval: signing an entry

- A request is an **unsigned entry** at the end of the register, with an amber mark in the margin. Entries above never move.
- "Review and sign" expands a slip below that entry. Only one slip is open at a time. Arrivals never open one.
- **Friction:** one step is "Sign". Two steps is "Sign", then a restated sentence with "Confirm signature". Three steps adds typing the item name. Missing level means three.
- **Focus:** opening moves focus to the slip heading. Signing moves it to the signature line. Nothing advances by itself.
- **Several pending:** a sticky line reads "‹n› entries need a signature. Go to the oldest". `n` and `p` move between unsigned entries. There is no batch signing.
- **Undo:** same two designs as Direction 01. With backend support, "Strike signature" until the action starts.
- **Stale:** an expired entry is closed with "Not signed in time. Not run." A changed request becomes a **new entry** that refers to the old one, which suits the metaphor and removes the revision problem from the screen.
- **Connection loss:** a ruled line is inserted, "Record interrupted at ‹time›". Signing is off until the register is verified. An unconfirmed signature is drawn as a dashed line with "Not confirmed".
- **Announcements:** the same single polite region and batching as Direction 01.
- Rules S1 to S14 in `direction-01.md` apply unchanged.

**Weakness:** the request sits at the end of a growing document. While the operator reads higher up, it is off screen, and only the sticky line reports it.

## 9. Graph: printed plates

The outline is the main view of discovered items. The map is a **plate**: a still figure drawn when the operator asks. It never changes while being looked at. A caption says "Drawn at ‹time›. ‹n› items added since. Redraw". Redrawing keeps the position of every item already on the plate, and keeps pan and zoom.

This gives perfect stability and weak liveness. The brief wants a graph that fills in, so this is a real compromise. At a few hundred nodes, a plate is drawn once per request, so growth has no ongoing cost.

## 10. Log

The log is an appendix on its own page, with the same follow and pause rules as Direction 01. In the register, each stage entry quotes only its last line, refreshed at most once every two seconds. It is not a live region. Redaction prints as `[redacted]` in view, copy and export.

## 11. Scope and coverage

Scope is front matter: "Excluded" first, then "Included", with the sentence "Where both apply, the exclusion wins." Coverage is a table of entries, where **Not checked** is an explicit line reading "Not checked", never a missing line. Excluded items keep their line, with the rule that matched.

## 12. Component styling

Rules, indents and hanging numbers. No cards, no panes, radius 0. Buttons are underlined text with a visible box, and only "Sign" is filled.

## 13. Motion

The least of the three. New entries fade in over 110ms if the operator is at the end, and simply exist otherwise. A slip opens as a 150ms disclosure. A signature appears as a 240ms opacity change. Reduced motion: disclosure and signature are instant.

## 14. Mobile behaviour

The best of the three. The margins fold into a line above each entry. At 320px it is still a document. Evidence tables scroll inside a focusable, labelled region.

## 15. Accessibility

Ordered list, real headings, stable anchors, browser find works on the page. Very long jobs need paging by stage rather than virtualisation, so that find keeps working. Target: WCAG 2.2 AA.

## 16. Performance cost

Estimated initial route: 75 to 95KB gzipped JS. The plate is lazy. Literata's size in a subset is unknown to Lithic. A comparable serif was recorded at 122KB for one roman face in an earlier project, so fonts are the budget risk here.

## 17. Stack

React, Vite, TypeScript, Tailwind for tokens and layout, Radix only for dialog and menu. No Motion. The map needs a layout routine and SVG, with no interactive graph library.

## 18. Complexity and risks

| Risk | Response |
|---|---|
| Too slow for an expert who wants density | Compact setting, strong filters. It would still show less at once than 01. |
| Live monitoring of several things at once is weak | Accept, or choose 01 |
| Serif reading tone may feel like a report, not an instrument | Prototype the live job first |
| Long documents get heavy | Page by stage |

## 19. Pattern IDs

`typography-typeface-selection-and-pairing`, `typography-opentype-features-axes`, `layout-page-shells`, `layout-component-recipes`, `design-motion-tokens` (disclosure), `design-theme-tokens`, `a11y-overlay-focus-management`, `a11y-press-keyboard-parity`, `compare-reduced-motion`.

**Original, no source in Lithic:** the register metaphor, signing, plates, entry numbering, coverage lines, log and live-region policy.
