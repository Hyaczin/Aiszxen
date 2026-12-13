# Design system: Direction 01, Hold Line

Revision 3. Values are in `design-tokens.json`. Approval rules are in `direction-01.md`, section 8, and are not repeated here.

## 1. Principles

1. **Left is recorded, right is held.**
2. **One colour, one job.** A second meaning needs a shape or a word.
3. **Words first.** Every state has a visible text label.
4. **The backend is the author of facts.** Levels, counts and scope are displayed, never computed or softened. **One exception, by the owner's decision:** whether content is shown or hidden is derived by the dashboard from where the content comes from (section 5), because the backend does not supply it.
5. **Absence is a state.** Undecided, not yet checked, hidden, not connected and empty look different.
6. **Severity is the loudest thing in the data.** Nothing else in lists, tables or the graph is a filled block of colour.
7. **Severity, risk and confidence never share a form.** See 4.1 and 4.7.

## 2. Colour roles

| Token | Dark | Light | Job |
|---|---|---|---|
| `bg` | `#141210` | `#f6f3ef` | Page, graph, log |
| `surface-1` | `#1c1917` | `#fdfcfa` | Panes, bay |
| `surface-2` | `#262220` | `#ece7e1` | Table heads, nodes, inputs, bands |
| `surface-3` | `#322c29` | `#dfd8d0` | Hover and selected rows |
| `text` | `#f2eeea` | `#1c1917` | Main text |
| `text-2` | `#bdb5ae` | `#4f4842` | Secondary text |
| `text-3` | `#9c938b` | `#655c54` | Times, hints, controls not yet available |
| `border-control` | `#857b73` | `#7d736a` | Inputs, buttons, gauges |
| `border-subtle` | `#3a3430` | `#d3cbc2` | Decorative dividers only |
| `brand-line` | `#d18a67` | `#8c4f33` | The line, and the mark of things that crossed it |
| `brand-fill` | `#8c4f33` | `#8c4f33` | Ordinary primary buttons. Never Approve. |
| `hold` | `#f59e0b` | `#f59e0b` | Small "waiting" mark. Never holds text. |
| `hold-edge` | `#f59e0b` | `#7d4e00` | Edge of that mark |
| `link` | `#7fb0d9` | `#2a618f` | Links, selection, focus ring |
| `live` | `#05a5c4` | `#00667b` | Running, live |
| `sev-1` | `#ff8fab` | `#a3123f` | Severity **critical**: edge and gauge |
| `sev-1-fill` | `#a3123f` | `#a3123f` | Severity **critical**: fill of the label |
| `on-sev-1` | `#f2eeea` | `#fdfcfa` | Text on that fill |
| `sev-2` | `#f07fa6` | `#9c2a58` | Severity **high**: gauge and label |
| `sev-3` | `#cf8aa6` | `#854461` | Severity **medium**: gauge and label |
| `sev-4` | `#a8939c` | `#69555e` | Severity **low**: gauge and label |
| `sev-5` | `#9c938b` | `#655c54` | Severity **info**: gauge and label |
| `risk-edge` | `#bdb5ae` | `#4f4842` | Outline of the risk plate. The plate has no fill. |
| `risk-text` | `#f2eeea` | `#1c1917` | "Risk ‹n›" inside the plate, and the level name |
| `scope-out` | `#bdb5ae` | `#4f4842` | Out of scope: slash, edge, words |
| `scope-unchecked` | `#857b73` | `#7d736a` | In scope, not yet checked: dashes and hatching, not words |
| `scope-checked` | `#f2eeea` | `#1c1917` | In scope, checked: solid edge, words |
| `scope-undecided` | `#bdb5ae` | `#4f4842` | Scope not decided: question mark, words |
| `find` | `#2a4a63` | `#c5dcee` | Search match background |

### Changed in this revision

| Token | Dark | Light |
|---|---|---|
| `risk-edge` | New, `#bdb5ae` | New, `#4f4842` |
| `risk-text` | New, `#f2eeea` | New, `#1c1917` |

No existing colour value changed. The severity slots now have the owner's names. The token names `sev-1` to `sev-5` stay, with **`sev-1` as the highest**, and the mapping is written in `design-tokens.json` under `mapping`. The owner's lists run from low to high, so the order must be read from the mapping, never from the number.

The scope and risk colours repeat neutral values on purpose. They differ by **shape and words**, so they work in greyscale and cannot be confused with severity.

## 3. Contrast

**WCAG 2.x formula.** The orchestrator's script confirmed the rows of revision 2. Rows new in this revision are marked * and have not been run through it yet. They repeat the values of `text-2` and `text`. Text needs 4.5:1. Control edges and graph marks need 3:1.

### Dark

| Colour | `bg` | `surface-1` | `surface-2` | `surface-3` | Result |
|---|---|---|---|---|---|
| `text` `#f2eeea` | 16.19 | 15.15 | 13.66 | 11.91 | Text, all |
| `text-2` `#bdb5ae` | 9.24 | 8.65 | 7.80 | 6.80 | Text, all |
| `text-3` `#9c938b` | 6.19 | 5.80 | 5.22 | 4.56 | Text, all |
| `border-control` `#857b73` | 4.52 | 4.23 | 3.81 | 3.32 | UI only |
| `border-subtle` `#3a3430` | 1.53 | 1.43 | 1.29 | 1.12 | Decorative, never the only boundary |
| `brand-line` `#d18a67` | 6.71 | 6.28 | 5.66 | 4.94 | Text, all |
| `brand-fill` `#8c4f33` | 2.92 | 2.73 | 2.46 | 2.15 | Fill only, with a `brand-line` edge. Fails as text and as a line. |
| `hold` `#f59e0b` | 8.70 | 8.14 | 7.34 | 6.40 | Mark |
| `link` `#7fb0d9` | 8.11 | 7.59 | 6.84 | 5.97 | Text, all |
| `live` `#05a5c4` | 6.39 | 5.98 | 5.39 | 4.70 | Text, all |
| `sev-1` `#ff8fab` | 8.69 | 8.14 | 7.33 | 6.39 | Edge and gauge |
| `sev-1-fill` `#a3123f` | 2.42 | 2.26 | 2.04 | 1.78 | Fill only. The `sev-1` edge draws its boundary. |
| `sev-2` `#f07fa6` | 7.38 | 6.90 | 6.22 | 5.43 | Text, all |
| `sev-3` `#cf8aa6` | 6.98 | 6.53 | 5.88 | 5.13 | Text, all |
| `sev-4` `#a8939c` | 6.51 | 6.09 | 5.49 | 4.79 | Text, all |
| `sev-5` `#9c938b` | 6.19 | 5.80 | 5.22 | 4.56 | Text, all |
| `risk-edge` `#bdb5ae` * | 9.24 | 8.65 | 7.80 | 6.80 | Plate outline, all |
| `risk-text` `#f2eeea` * | 16.19 | 15.15 | 13.66 | 11.91 | Text, all |
| `scope-out` `#bdb5ae` | 9.24 | 8.65 | 7.80 | 6.80 | Text, all |
| `scope-unchecked` `#857b73` | 4.52 | 4.23 | 3.81 | 3.32 | UI only. Its words use `text-2`. |
| `scope-checked` `#f2eeea` | 16.19 | 15.15 | 13.66 | 11.91 | Text, all |
| `scope-undecided` `#bdb5ae` | 9.24 | 8.65 | 7.80 | 6.80 | Text, all |

### Light

| Colour | `bg` | `surface-1` | `surface-2` | `surface-3` | Result |
|---|---|---|---|---|---|
| `text` `#1c1917` | 15.81 | 17.06 | 14.23 | 12.38 | Text, all |
| `text-2` `#4f4842` | 8.12 | 8.76 | 7.31 | 6.36 | Text, all |
| `text-3` `#655c54` | 5.91 | 6.38 | 5.32 | 4.63 | Text, all |
| `border-control` `#7d736a` | 4.19 | 4.52 | 3.77 | 3.28 | UI only |
| `border-subtle` `#d3cbc2` | 1.45 | 1.56 | 1.31 | 1.14 | Decorative, never the only boundary |
| `brand-line` `#8c4f33` | 5.79 | 6.24 | 5.21 | 4.53 | Text, all. Narrow on `surface-3`. |
| `brand-fill` `#8c4f33` | 5.79 | 6.24 | 5.21 | 4.53 | Fill |
| `hold` `#f59e0b` | 1.94 | 2.09 | 1.75 | 1.52 | Fails alone. Always with `hold-edge`. |
| `hold-edge` `#7d4e00` | 6.41 | 6.92 | 5.77 | 5.02 | Edge only |
| `link` `#2a618f` | 5.92 | 6.39 | 5.33 | 4.64 | Text, all |
| `live` `#00667b` | 5.96 | 6.43 | 5.36 | 4.67 | Text, all |
| `sev-1` `#a3123f` | 6.99 | 7.54 | 6.29 | 5.48 | Edge and gauge |
| `sev-1-fill` `#a3123f` | 6.99 | 7.54 | 6.29 | 5.48 | Fill |
| `sev-2` `#9c2a58` | 6.58 | 7.10 | 5.92 | 5.15 | Text, all |
| `sev-3` `#854461` | 6.34 | 6.83 | 5.70 | 4.96 | Text, all |
| `sev-4` `#69555e` | 6.20 | 6.69 | 5.58 | 4.86 | Text, all |
| `sev-5` `#655c54` | 5.91 | 6.38 | 5.32 | 4.63 | Text, all |
| `risk-edge` `#4f4842` * | 8.12 | 8.76 | 7.31 | 6.36 | Plate outline, all |
| `risk-text` `#1c1917` * | 15.81 | 17.06 | 14.23 | 12.38 | Text, all |
| `scope-out` `#4f4842` | 8.12 | 8.76 | 7.31 | 6.36 | Text, all |
| `scope-unchecked` `#7d736a` | 4.19 | 4.52 | 3.77 | 3.28 | UI only. Its words use `text-2`. |
| `scope-checked` `#1c1917` | 15.81 | 17.06 | 14.23 | 12.38 | Text, all |
| `scope-undecided` `#4f4842` | 8.12 | 8.76 | 7.31 | 6.36 | Text, all |

### Text on fills

| Pair | Dark | Light |
|---|---|---|
| `on-brand-fill` on `brand-fill` | 5.54 | 6.24 |
| `on-brand-fill` on `brand-fill-hover` | 4.75 | 8.16 |
| `on-sev-1` on `sev-1-fill` | 6.70 | 7.54 |
| `on-find` on `find` | 8.06 | 12.36 |

The risk plate is **not** a fill. `risk-text` stands directly on the surface, so the tables above apply.

### Waiting against severity critical

| | First version | Since revision 2 |
|---|---|---|
| Amber against the critical label's fill, dark | 1.00 (`hold` / `sev-1`) | 3.60 (`hold` / `sev-1-fill`) |
| Form | Both filled blocks with dark text | Small square with plain text, against a filled block with light text |

The `sev-1` edge is still about 1.00:1 against amber. They are told apart by form, size and word, not by lightness. `hold` against `brand-line` is 1.30:1 in dark, so those two also rely on form.

**The ramp gets quieter at each step.** On `bg`, dark: 8.69, 7.38, 6.98, 6.51, 6.19. Light: 6.99, 6.58, 6.34, 6.20, 5.91. The steps are small, so the gauge and the word carry the order.

## 4. Marks

### 4.1 Severity

Always gauge **and** word. The gauge is four stacked cells, 14px wide and 20px high, filled from the bottom.

| Severity | Token | Cells filled | Label |
|---|---|---|---|
| critical | `sev-1` | 4 | Filled block: `sev-1-fill`, `on-sev-1`, 1px `sev-1` edge |
| high | `sev-2` | 3 | Plain word, weight 600 |
| medium | `sev-3` | 2 | Plain word, weight 450 |
| low | `sev-4` | 1 | Plain word, weight 450 |
| info | `sev-5` | 0, outline | Plain word, weight 450 |
| Not recognised | None | `?` in a solid box | The backend's text as received |

The names are the owner's, shown as written. **Severity is never shown as a number.** Results are grouped by level by default, so the order does not depend on reading the gauge. Try it in greyscale before fixing it.

### 4.2 Waiting

A 12px amber square with a `hold-edge` outline, then "Waiting" or the count in `text`. It gains importance from its **place** at the line and from size (the count in the Hold column is 28px), never from a filled block.

### 4.3 Job, stage and action status

| State | Mark | Colour |
|---|---|---|
| Queued, or approved and not started | Hollow circle | `text-3` |
| Running | Half-filled circle, still | `live` |
| Waiting for you | Amber square | `hold` |
| Stopping | Half-filled square, still | `text-2` |
| Stopped | Square | `text-2` |
| Finished | Filled circle | `text-2` |
| Failed | Cross and the word, weight 600 | `text` |
| Cancelled by stop | Hollow circle with a line through it | `text-2` |
| Not known | `?` in a solid circle | `text-2` |

There are no filled blocks here, so status does not compete with severity. "Finished" is neutral, because finishing does not mean that nothing was found.

### 4.4 Scope states

Two facts, always shown together: is it in scope, and has it been checked.

| State | Node or cell | Mark | Words | What can be done |
|---|---|---|---|---|
| **Out of scope** | No fill, solid `scope-out` edge, label in `text-2` | Circle with a slash | "Out of scope: excluded by ‹rule›" or "Out of scope: no rule covers it" | View the rule. No job start, no Approve. |
| **In scope, not yet checked** | `surface-1`, **dashed** `scope-unchecked` edge, hatched band | Hollow square | "In scope, not yet checked" | Start a job, approve actions |
| **In scope, checked** | `surface-2`, solid `scope-checked` edge | Square with a bar | "In scope, checked" and the outcome | View results and evidence |
| *No decision supplied* | No fill, solid edge | `?` | "Scope not decided" | None. No job start, no Approve. |

**Dashes mean "not yet checked" and nothing else**, anywhere in the product.

### 4.5 Finer facts under the three states

| State | Detail | Words |
|---|---|---|
| Out of scope | Excluded | "Excluded by ‹rule›. Exclusions always win." and any include rule it overrode |
| Out of scope | Uncovered | "No rule covers this item." |
| Not yet checked | Never tried | "No check has run." |
| Not yet checked | Partly | "‹n› of ‹n› checks done." Results so far are shown. |
| Not yet checked | Check failed | "A check failed: ‹reason›." |
| Not yet checked | Denied, expired or stopped | "Not run: denied" / "expired" / "job stopped" |
| Checked | Results found | "‹n› results" |
| Checked | Nothing found | "Nothing found in ‹n› checks" |
| No check data | Backend sent none | "In scope. No coverage data." Never shown as checked. |

**An item is "checked" only when every planned check for it is complete.** Partly checked and failed therefore count as not yet checked. This can understate progress and never overstates it.

"No coverage data" uses the `?` mark with a solid edge. It is listed on its own, because the data is missing.

### 4.6 Counts

- Items always add up: out of scope, not yet checked, checked, and, only if there are any, not decided and no coverage data.
- Severity counts carry: "‹n› in-scope items checked, ‹n› not yet checked (‹n› partly)." Out-of-scope items are a separate count and never part of "not yet checked".
- A result count of zero appears only if at least one in-scope item is checked, and always with the coverage line. If no item is checked, the count is replaced by "Not yet checked". Without coverage data, empty cells stay empty and the caption says: "No coverage data. Empty cells do not mean zero."
- Results from an item that was excluded later are kept under "From items now out of scope", outside the totals. Their number is stated.

### 4.7 Risk and confidence

Three scales, three forms:

| Scale | Belongs to | Form | Never |
|---|---|---|---|
| **Severity** | A result | Vertical gauge in rose, and the word | A number, a plate, a place in the Hold column |
| **Risk** | A proposed action | A neutral outlined plate that contains the **word and the number**: `Risk 4`, then the level name | A gauge, bars, a colour, a place on a result |
| **Confidence** | A result | **No mark.** The word with its label: "Confidence high", or plain under a column head "Confidence" | The bare word "high" without label or column head |

**The risk plate**

| Level name | Plate | Outline | Fixed description |
|---|---|---|---|
| `passive` | `Risk 1` | 1px | "Lowest of five risk levels." |
| `active_safe` | `Risk 2` | 1px | "Second of five. The word 'safe' is part of the backend's name. It is not a promise." |
| `active_noisy` | `Risk 3` | 1px | "Third of five. The highest level that can be allowed to run automatically." |
| `intrusive` | `Risk 4` | 2px | "Fourth of five. Always needs your decision." |
| `destructive` | `Risk 5` | 2px | "Highest of five. Always needs your decision, with typing." |
| Missing or unknown | `Risk ?` | 2px | "Risk not supplied" or "Risk not recognised: ‹text as received›. Treated like the highest level." |

- The plate is 20px high, `risk-edge` outline, no fill, 2px radius, "Risk ‹n›" in 12px weight 600, `risk-text`. **The number never appears without the word "Risk".**
- In the bay, in a group, in a confirmation and in settings it reads "Risk 4 of 5", with the description. In rows it is short: plate and name. Screen readers always hear "risk 4 of 5, intrusive".
- Level names are identifiers from the backend. They are set in Plex Mono, exactly as written, so that they read as names.
- The descriptions say only what this interface knows: the position and the handling. If the backend supplies its own description, it is shown as well.
- **Form check:** five levels of severity and five of risk are told apart by outline against gauge, by neutral against rose, and by the word "Risk" in the plate. They never stand in the same column or on the same object.

### 4.8 Action nodes

| Kind | Look |
|---|---|
| Approved action | 24px high, square corners, 3px `brand-line` bar at the start edge, "Action #‹id›", status mark |
| Automatic steps for one item, if enabled | The same without the rust bar, "Automatic ‹n›" |
| More than fits the three places | The third node collects the rest: "‹n› actions", and "‹n› automatic" if there are any. It opens a list. |

Places are used **in order of arrival**. None is reserved for automatic steps. By default every action is approved, so the rust bar is on all of them and does not tell them apart. That is accepted. The greyscale test asks if the bar is still useful (n11).

Item nodes are 40px high with a type icon and have no bar. Action nodes never carry severity, scope or coverage marks, and are never part of item counts.

## 5. Masked and raw content

**Redaction is a transform, not a status.** The backend does not say, for a file, a field or a log block, whether it was redacted, and will not in v1. Report-derived content has already been masked. Raw evidence files are never modified. The dashboard therefore **derives** what it may show, and it does so from one fact only: the way the content was served.

| Class | What belongs to it | Shown |
|---|---|---|
| **Masked** | Content that was served through the redactor: results and report views, and what they quote | Yes, to everyone |
| **Raw** | Raw evidence files: tool output, logs, screenshots. They are unconfirmed. | **Hidden by default.** Operator only, by a recorded reveal, one item at a time |

**Rules for deriving it**
1. The class comes from the **source**, never from looking at the content. The absence of something that looks like a secret proves nothing.
2. **Anything not known to have passed through the redactor is raw.** A new or unknown source is raw until someone decides otherwise.
3. The **server part of the dashboard** decides. The browser is told the class and never works it out. Raw content is not sent, only a neutral label, type, size and time.
4. **Screenshots are always raw.** The redactor works on text.
5. "Masked" means that the redactor has run. It does not promise that nothing sensitive is left, and the interface never says so.
6. Item attributes, names and titles are shown only if they too are served through the redactor. Otherwise they are raw (to be checked in phase 0).

Two things that must never look alike:

| | **Masked value** | **Hidden raw item** |
|---|---|---|
| Meaning | The redactor replaced a value | The file is as collected. Nothing in it was masked. |
| Look | `[redacted]`, mono, solid 1px edge on `surface-3`, inline | A whole block on `surface-2` with a closed-eye icon and a sentence |
| In the browser | The original was never sent | **The content is not sent** |
| Reveal | Never, for anyone, from this place | Operator only, one item at a time |

`[redacted]` stands for the redactor's own replacement text, shown as received.

### 5.1 States of a hidden raw item

One item is one raw evidence file, or one block of raw log output. There is no "reveal all". Reveal arrives with release 1b. **In release 1 the operator also sees the hidden state without a button.**

| State | Operator | Reviewer |
|---|---|---|
| **Hidden** | "Not shown. This is a raw file. Secrets in it were not masked." Button, from 1b: "Reveal this item" | The same sentence. **No control in the page.** "Only an operator can reveal this." |
| **Asking** | An inline panel: "This file is as collected and may contain secrets. If you reveal it, your name, the time and this item are recorded." Optional reason. "Keep hidden", "Reveal and record". Focus goes to the sentence. | None |
| **Recording** | "Recording." Nothing is shown yet. | None |
| **Revealed** | The content in a 2px `text` frame. Heading: "Revealed. Raw file, not masked. Recorded as #‹id› at ‹time›." Button: "Hide now". Focus goes to this heading, unless the operator has moved on. | Still hidden. The record of the reveal is visible in the document: who, when, which item. |
| **Failed** | "Not revealed. The reveal could not be recorded." | None |
| **No reply** | "Not revealed. The request may have been recorded." with "Try again" | None |
| **Not connected** | Reveal is off, with the reason | None |

**Order on the server:** check the role, write the record, then send the content. No record, no content.

**It hides again** on "Hide now", on leaving the page, on reload, and after 10 minutes without activity in the app. One minute before, "Keep showing" is offered. The content is dropped from memory and is never stored. Revealing it again creates a new record. A reveal does not change the class of the file, and changes nothing for others.

### 5.2 Effect on other functions

| Function | Masked content | Hidden raw item | Revealed raw item |
|---|---|---|---|
| Copy | Gives the masked text, with `[redacted]` | Nothing to copy | No Copy button. Copying a selection gives "[not copied: raw file]". |
| Download | Operator only. Reviewer downloads are off in the first release. | Off | Off |
| Find | Finds the masked text | Not searched: "‹n› raw files were not searched." | Still not searched |
| Server filters, counts, previews | Work on masked content only | Left out, with a count | Left out |
| Export and reports | Included | "Withheld: raw files", with a count | **Still withheld** |
| Names and labels | As served through the redactor | A neutral label: "‹type› ‹n›", because a file name can contain a secret | The name is part of the revealed content |

The copy rule prevents slips. It cannot stop someone who is determined to copy what is on their screen.

**In a request (live and approval phase, not approved yet):** a field that was not served through the redactor is hidden, and then there is no Approve control. After a reveal there is still none until the operator activates **"Continue with this request"**, which stands after the revealed content. No timer replaces that step. If the field hides again, Approve goes with it. The full rule is contract C in `direction-01.md` 8.12. A request with hidden content can never be part of a group.

## 6. Typography

| Role | Face | Size / line | Weight |
|---|---|---|---|
| Page and request title | Plex Sans | 20 / 28 | 600 |
| Section title | Plex Sans | 16 / 24 | 600 |
| Cockpit text, rows | Plex Sans | 14 / 20 | 450 |
| **Document text** | Plex Sans | 16 / 26 | 450 |
| Secondary | Plex Sans | 13 / 18 | 450 |
| Table head | Plex Sans | 12 / 16 | 600 |
| Node label | Plex Sans | 12 / 16 | 450 |
| Identifiers, log, evidence | Plex Mono | 13 / 20 | 400 |
| Large figure | Plex Sans | 28 / 36 | 600 |

- Sizes in rem, at least 12px. `font-synthesis: none`. `tabular-nums` in tables and times.
- Long identifiers wrap. If cut, they are cut in the middle, and the full value is available on focus and copy.
- Render real strings before committing: long identifiers, addresses, figures with units.

## 7. Space, shape, depth

Space 2, 4, 8, 12, 16, 24, 32, 48. Rows 28, 36, or 44px on coarse pointers. Radius 0 for panes, 2px for controls, 4px for overlays. One shadow, for overlays. Breakpoints 480, 768, 900, 1024, 1280, 1440, 1600.

## 8. Components

### Queue row

Two views of the same requests, switched with "By set | Each request". **By set is the default,** because grouped review is the normal way of working. The choice is remembered.

| Row | Content | Opens |
|---|---|---|
| **Set** | Risk plate and name, action, "‹n› identical", time of the oldest, "Review group" | A frozen group |
| **Request** | Risk plate and name, action, item, waiting time, time left. If it cannot be grouped, the reason in the bay. | That request |

- The whole row is one native button with one function. A row never decides.
- Rows are in order of arrival, a set by its oldest request. New sets go to the end. A set's count may rise in place.
- A single row stays a single row. If a second identical request arrives: "‹n› requests could now be grouped. Regroup", after the list.
- Two sets that look alike carry the note from contract A.
- While a group is open on Live job, the waiting list folds to one line: "‹n› more waiting. Show".

"Deny several" is a separate mode with its own heading and native checkboxes. It comes in phase 3.

### Bay

Fields, focus and messages: `direction-01.md` 8.3 to 8.9.

| State | Content |
|---|---|
| Empty, none waiting | "Nothing is waiting for you. You decide every action in this job." If automatic running is on: "Nothing is waiting for you. Steps up to ‹level› run without asking." |
| Empty, some waiting | "‹n› waiting." with "Open the oldest", placed at the top, away from the decision controls |
| Settling | Full content. Controls use `text-3` and `aria-disabled`. |
| Ready | Controls use `text` |
| Confirming | Restated sentence, "Go back", "Confirm approval", below the first controls. Nothing above shifts, and no space is reserved on requests that do not need it. |
| Sending, approved, denied, refused, not confirmed | Outcome line. The controls are gone. |
| Replaced, expired, withdrawn, decided elsewhere | Status line. The controls are gone. |
| Out of scope, or scope not decided | The reason. Deny only. |
| Hidden field | "Part of this action is hidden. Reveal it to approve." Deny only. |
| Revealed, not continued | Deny, and "Continue with this request" after the revealed content. No Approve. |
| Connected again, unchanged | "Connected again. This request has not changed." and "Continue with this request". No Approve or Deny until then. |
| Stop requested, not yet accepted | "Stop requested. Approval is off." Deny stays, as long as the server answers. |
| Job stopping | "The job is stopping. This can no longer be approved." No controls. The line takes the **same height** as the control row, so nothing moves. |

### Grouped card

```
┌ Group of ‹n› identical requests, fixed at ‹time› ─────┐
│ [Go to decision]                                      │
│ ‹action›     [Risk 1 of 5] passive                    │
│ Lowest of five risk levels.                           │
│ All in scope by ‹rule›                                │
│ Why, effect, exact action: shared, shown once         │
│ Contains removed values. The server reports them as   │
│ the same for all members.                             │
│                                                       │
│ ‹n› of ‹n› have something different. [Go to the first]│
│  1 [x] ‹item›                                       ▸ │
│  2 [x] ‹item›                                       ▾ │
│        #‹id›  Where ‹item›  Exact action ‹full›  …    │
│  3 [x] ‹item›                                       ▸ │
│        New item. Different rule: ‹rule›               │
│  4 [ ] ‹item›  left out, stays in the queue         ▸ │
│  5  –  ‹item›  Replaced by #‹id›. Not in this group.  │
│                                                       │
│ ‹n› later identical requests are not in this group.   │
│ Decision on ‹n› requests                              │
│ [Deny these ‹n›]                                      │
│ [Continue to approve these ‹n›, risk passive]         │
└───────────────────────────────────────────────────────┘
```

- **One 28px line for each member,** with a second line only where something differs or the name is long. Item names are never cut.
- The ID is in the unfolded part, in the spoken name of the box, in the confirmation and in the result.
- All members are on the page. The list is not virtual and has no scroll area of its own.
- "Different", "New item" and "Failed here before" come from the server as facts. They are plain words, not a severity.
- After the decision, every member keeps its row and shows its own result.

Rules: `direction-01.md` 8.5. Size in the bay and key presses: `pages.md`, page 5.

### Activity stream

An ordered list, newest at the end, with the same follow and pause behaviour as the log. **One entry for each action.** Its position never changes. Its status word does.

| Moment | Words |
|---|---|
| Approval recorded | "#‹id› Approved by ‹name›. Not started." |
| Running | "#‹id› Running since ‹time›." |
| Finished, with discoveries | "#‹id› Finished. ‹n› new items, ‹n› results." |
| Finished, nothing new | "#‹id› Finished. Nothing new found." |
| Failed | "#‹id› Failed: ‹reason›." and what stays not yet checked |
| Cancelled before starting | "#‹id› Approved. Not run. Cancelled by stop." or "Taken back." |
| Interrupted | "#‹id› Stopped while running. Results may be incomplete." |
| No report | "#‹id› Outcome not known." |
| Automatic, if enabled | "Automatic. ‹action› on ‹item›, allowed up to ‹level›." then the same moments |
| Setting changed | "Automatic running changed from ‹state› to ‹state› by ‹name›." It has no action ID and is not counted as an action. |
| Stop | "Stop requested by ‹name›." "Stop accepted." "Stopped." |

Neighbouring automatic steps of the same type and rule fold into one line: "‹n› automatic steps: ‹action›". It can be unfolded to show every step. A line with a failed step says so: "‹n› failed". An approved group also has one line, which unfolds to its members. Each member has its own ID, status and outcome.

Empty: "No actions yet. Actions you approve will appear here." If automatic running is on, it adds: "So will steps that run without asking."

### Automatic running control

```
Automatic running
  This engagement allows     ( ) Off  ( ) Up to passive  ( ) Up to active_safe
                             ( ) Up to active_noisy
  This job                   (o) Off  ( ) Up to passive
  What applies now           Off. You decide every action.
Intrusive and destructive actions always need your decision.
```

- Native radio buttons. Each level shows its risk plate and description. The job offers nothing above the ceiling and says why: "Limited to ‹level› by the engagement."
- "What applies now" is the server's answer, not a sum made by the browser.
- The short form stands above the Hold column on Live job: "Automatic: off", or "Automatic: up to ‹level›" with "Turn off". The text links to the setting.

Rules: `direction-01.md` 8.11.

### Severity by confidence matrix

| Part | Form |
|---|---|
| Rows | critical, high, medium, low, info, each with gauge and word. Only the **label** "critical" is a filled block, never its cells. |
| Columns | Confidence high, medium, low, then "Not supplied" only if there are any, then total |
| Cells | A number in plain text, which is a link that filters the list. At least 24px high. |
| Active cell | 2px `link` outline, `aria-current`, and the words "Showing severity critical, confidence high" above the list |
| Semantics | A real table with caption and row and column heads |

It counts all results, whatever filter is active, and says so. Coverage rules: 4.6.

### Document entry

```
 ‹n›   ‹time›   Title of the entry                     │ Decision
                Text, up to 72 characters a line.      │ Approved by ‹name›
                Evidence: ‹file›                       │ ‹time›, request #‹id›
```

Number margin 96px, text up to 72 characters, a neutral 1px rule in `border-control`, decision margin 240px. The rule is **not** the hold line and is never rust. Numbers come from the backend's record and are stable identifiers. Stages may run in parallel, so numbers within a stage may have gaps. The document says so once.

### Buttons, tables, overlays, focus

- **Buttons:** primary (rust fill), standard (outlined), plain (underlined). Approve, Deny, Stop and Reveal are all standard. There is no red button.
- **Tables:** sticky `th` with `inset-block-start: 0`, sort buttons with `aria-sort`, labelled lists below 768px.
- **Overlays:** the browser's own `dialog` for unsaved settings, and its own popover for help, menus and tooltips (to be confirmed in phase 0, `tech-and-budget.md`). Approval, Stop and Reveal use inline panels, so they never cover the record. **Live job and Approval queue have no modal dialog.** A modal dialog makes the rest of the page inert, and the live regions with it, so the dialog on the settings page has a message line of its own. No modal opens by itself.
- **Focus:** 2px `link` ring, 2px offset, `scroll-padding` under sticky parts.

## 9. States shared by all pages

| State | Pattern |
|---|---|
| Loading, longer than 300ms | "Loading ‹thing›." Size kept. No false figures. |
| Empty, checked | What was checked, and that nothing was found |
| Empty, not checked | That it was not checked |
| Error | What failed, what still works, "Try again". Earlier data stays, with its time. |
| Disconnected, live page | The reserved band under the header: `surface-2`, 2px `text` borders, weight 600. Text as in `direction-01.md` 8.9. Its 44px are always there, so nothing moves. |
| Not live | "As of ‹time›." |
| Reviewer | "Read only" in the header, document layout, no action controls |

## 10. Voice

Short and factual. Name the action and the item. Say what did not happen: "It was not run." Never say "safe", "clean" or "all clear". Say "requested" until the server has confirmed.

**One exception:** `active_safe` is the backend's name for a risk level and is shown exactly as written. It appears only as that identifier, in mono, beside its risk plate, and in full views with the description "The word 'safe' is part of the backend's name. It is not a promise." No sentence of ours calls an action, item or level safe.

Names of severity, confidence and risk are shown in lower case, as the owner wrote them.
