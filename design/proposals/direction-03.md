# Direction 03: Survey Sheet

**One idea:** the engagement is a territory being charted. The map is the application. Items, coverage, results and requests are layers drawn on one sheet, and the operator works by going to a place.

Complexity: high.

## 1. Concept

Survey charts show what is known, what is approximate and what was never surveyed, and they mark the unsurveyed areas plainly. That is exactly the coverage problem in the brief. Survey Sheet fills the viewport with the map, puts instruments at the edges, and pins requests to the item they concern.

## 2. Rationale

- "Where" is half of every decision. Here a request is seen next to the item, its neighbours and its scope boundary.
- Unsurveyed territory is a strong, honest image for "not checked".
- It is the most distinctive of the three and gives the graph its largest stage.

## 3. Palette

Chart tones: deep slate water at night, pale paper by day. Not black, not neon.

| Role | Dark | Light |
|---|---|---|
| Sheet / panel | `#0f1a1f` / `#1a2a32` | `#e9ece2` / `#fbfbf6` |
| Text / secondary | `#eaf0ef` / `#a6b8ba` | `#17211f` / `#46544f` |
| Line work and controls | `#728a8f` | `#6b7a75` |
| Surveying now (cyan) | `#05a5c4` | `#00667b` |
| Request pin (amber) | `#f59e0b` | `#f59e0b` as a fill with dark text |
| Scope boundary (rust) | `#d18a67` | `#8c4f33` |
| Selection (steel blue) | `#7fb0d9` | `#2a618f` |
| Severity, one colour | `#ff8fab` | `#a3123f` |

### Contrast, hand-calculated (WCAG 2.x). Not checked with a tool.

| Dark theme | on `#0f1a1f` | on `#1a2a32` | Need |
|---|---|---|---|
| Text `#eaf0ef` | 15.33 | 12.81 | 4.5 |
| Secondary `#a6b8ba` | 8.58 | 7.17 | 4.5 |
| Line work `#728a8f` | 4.84 | 4.04 | 3 |
| Cyan `#05a5c4` | 6.05 | 5.06 | 4.5 |
| Amber `#f59e0b` | 8.23 | 6.88 | 4.5 |
| Rust lifted `#d18a67` | 6.35 | 5.31 | 4.5 |
| Rust raw `#8c4f33` | **2.76 fail** | **2.31 fail** | Fill only. Light text on it: 5.55 |
| Selection `#7fb0d9` | 7.67 | 6.41 | 4.5 |
| Severity `#ff8fab` | 8.22 | 6.87 | 4.5 |

| Light theme | on `#e9ece2` | on `#fbfbf6` | Need |
|---|---|---|---|
| Text `#17211f` | 13.79 | 15.88 | 4.5 |
| Secondary `#46544f` | 6.65 | 7.66 | 4.5 |
| Line work `#6b7a75` | 3.76 | 4.34 | 3 |
| Cyan dark `#00667b` | 5.51 | 6.35 | 4.5 |
| Amber `#f59e0b` | **1.80 fail** | **2.07 fail** | Fill only. Dark text on it: 7.68 |
| Rust `#8c4f33` | 5.35 | 6.17 | 4.5 |
| Selection `#2a618f` | 5.48 | 6.31 | 4.5 |
| Severity `#a3123f` | 6.47 | 7.45 | 4.5 |

Text drawn on the map needs a solid plate behind it, because lines can pass under it. Plates use the panel colour, so the panel column applies.

## 4. Type system

**Roboto Flex**, one variable family. Its grade axis can strengthen labels on dark without changing their width, so labels do not reflow on theme change. **Commit Mono** for log and evidence. Shipping custom axes makes the file larger; only weight, width and grade would be kept.

Scale: 11 (map labels, uppercase, never essential alone) / 13 / 15 / 18 / 24.

## 5. Layout and grid

Full-bleed map. A 48px instrument bar at the top, a layer list at the start edge, an inspector at the end edge, a drawer at the bottom for log and tables. Everything except the bar can be put away.

## 6. Navigation

Spatial first. Levels of zoom are levels of detail: engagement, group, item, attributes. Every place has a URL. A searchable **gazetteer** (an index of items) is always one key away. The retro on INEX warns against an unfamiliar control as the only route to content, so the gazetteer and plain tables are full routes, not extras. Results, Reports and Settings are normal pages over the sheet.

## 7. Hero concept

The sheet itself, with a title block in the corner carrying engagement, scope and survey date.

## 8. Approval: pins and the slip

- A request appears as an amber pin on its item **and** as a row in the tray. The pin cannot approve. It can only be opened.
- Opening shows the **slip**, in a fixed place at the bottom centre. The slip never follows the pin, so pan, zoom and graph growth cannot move a button under the pointer.
- **Keyboard:** `q` opens the tray as a list. Arrows move, `Enter` opens the slip, focus goes to its heading. "Show on map" is optional and never required.
- **Friction:** the same one, two and three steps. At two and three, the map frames the item and its scope boundary before the confirmation appears.
- **Several pending:** pins on the same item stack into one pin with a number. The tray stays a flat list in arrival order. No batch approval.
- **Undo, stale and expired:** as Direction 01. An expired pin becomes a hollow outline with "Expired", and stays until dismissed.
- **Connection loss:** the sheet gains a band, "Chart not updating since ‹time›". Approval is off, and unconfirmed decisions are dashed.
- **Announcements:** the same polite, batched region. Pins are not announced, only tray entries.
- Rules S1 to S14 in `direction-01.md` apply unchanged.

**Weakness:** a request for an off-screen item has two places, pin and tray, and the operator must learn which one matters.

## 9. Graph

- Positions are written once and neighbours never move, as in Direction 01.
- A canvas draws lines and marks. Labels and controls are real DOM, projected on top, so they stay readable and focusable. The canvas repaints only when something changes (`creative-render-on-demand`) and its pixel ratio is clamped to 2 with a pixel cap (`creative-canvas-resize-dpr`).
- Below a set zoom, items merge into areas with counts. This handles more than a few hundred nodes, and it is the only direction that could reach thousands.
- The gazetteer tree is the non-graph equivalent. It is the default below 1024px.
- Moving to a place is a 400ms camera move that any input cancels. Reduced motion: an instant cut.

## 10. Log

In the bottom drawer, filtered to what is in view or to the whole job. The filter is always stated in words: "Showing lines for ‹n› items in view". Follow and pause rules, no live region, and `[redacted]` in view, copy and export, as in Direction 01.

**Risk:** filtering by view can hide a line the operator needed. The default is the whole job.

## 11. Scope and coverage

- The scope boundary is a drawn rust line. Excluded items sit outside it, hatched, with the matching rule on selection.
- Unsurveyed items have dashed outlines and the words "Not checked". "Checked, nothing found" has a solid outline and a small bar mark.
- **Risk:** a drawn boundary can suggest adjacency or containment that the rules do not express. The rule text always accompanies the line.

## 12. Component styling

Thin line work, title blocks, corner ticks, panels with square corners. Severity marks are gauges on the item plate, with the word beside them when selected and in every table.

## 13. Motion

The most of the three: camera moves, drawers, area merging. All answer an operator's action. Growth fades in without camera movement. Reduced motion removes camera moves and merging transitions entirely.

## 14. Mobile behaviour

The weakest. Below 1024px the gazetteer replaces the sheet, so the product becomes a list with an optional map and loses its identity.

## 15. Accessibility

Achievable, but most of the work is in the parallel route. Every state drawn on canvas must also exist in the gazetteer. That doubles the testing for each feature.

## 16. Performance cost

Estimated initial route: 110 to 145KB gzipped JS with the sheet loaded later, but the sheet is the product, so most sessions pay for it at once. Estimated sheet module: 40 to 70KB, mostly own code. The budget margin is thin.

## 17. Stack

React, Vite, TypeScript, Tailwind, Radix, Motion for the camera and drawers, and either React Flow or an own 2D canvas renderer. The canvas choice is what makes area merging good, and what makes this expensive.

## 18. Complexity and risks

| Risk | Response |
|---|---|
| Phase 1 is a read-only dashboard over results, where a map adds least | Would need its own phase 1 without the signature idea |
| Discovered items may have no meaningful geography | Positions mean only "found from". The legend must say so. |
| Two routes for everything | Budget the gazetteer first |
| Decorative chart styling | No compass roses, grids or coordinates that mean nothing |

## 19. Pattern IDs

`creative-render-on-demand`, `creative-canvas-resize-dpr`, `a11y-canvas-3d-content`, `compare-frame-loop`, `motion-velocity-preserving-interruption` (cancelable camera), `compare-reduced-motion`, `typography-opentype-features-axes` (grade), `typography-typeface-selection-and-pairing`, `design-theme-tokens`, `a11y-roving-focus-typeahead`, `a11y-press-keyboard-parity`.

The canvas notes are about WebGL. The INEX retro found they carry over to 2D canvas, but that is project evidence, not repository evidence.

**Original, no source in Lithic:** the chart concept, pins and slip, zoom levels, gazetteer, area merging, graph layout, log and live-region policy.
