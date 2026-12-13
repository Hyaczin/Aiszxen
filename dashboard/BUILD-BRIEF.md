# Build brief: Aiszxen dashboard, foundations and read-only phase

**Status: built, 2026-12-13.** The live view was approved later and is built too. See "Owner's approval, round 4" in `../design/proposals/decision.md`, and "Live view" in `handoff.md`. The text below is the original brief.

## Rules from the owner

- Build only foundations and the read-only phase. Live view, approvals, Stop, automatic running and reviewer downloads are **not approved**. Reveal is phase 1b. *(Changed on 2026-12-13: live view, approvals, starting jobs and Stop are approved for building. Reviewer downloads are not.)*
- **Do not read the engine source.** Read only this folder and `../design/proposals/`.
- `contract/API-CONTRACT.md` is the source of truth. If a field is missing, do not invent it. Add it to "Contract gaps" in `../design/proposals/handoff.md`.
- npm is approved in this folder only, with package install scripts turned off. The finished app makes no outside requests.
- Do not commit or push unless asked.

## Read first

1. `contract/API-CONTRACT.md` and `contract/sample/`
2. `../design/proposals/decision.md`, and "Contract gaps" in `handoff.md`
3. `design-system.md` sections 2 to 9, `pages.md` pages 1, 2, 3, 6, 7 and 8, `roadmap.md` phases 0 and 1, `tech-and-budget.md` sections 1 to 5

If they disagree: the contract wins on data, `decision.md` on scope, the spec on design. `[REDACTED]` in the contract is the real mask. The spec writes `[redacted]`.

## Stack

React, Vite, TypeScript, Tailwind for layout, a small router (8KB at most), IBM Plex Sans 450 and 600 and Plex Mono 400 bundled with their licence. Browser `dialog` and popover on trial. No graph, motion library or chart library.

## Foundations

1. CSS variables generated from `../design/proposals/design-tokens.json`, with no colour typed by hand.
2. A contrast script for every text and mark colour in both themes, and a size check: initial route under 150KB gzipped.
3. Dark by default, light available, no flash on load.
4. `/api` served from the sample files in development only, with a visible "Sample data" notice. Samples are never part of a production build.
5. A same-origin content security policy in the production build.

## Pages

| Page | Data | Must be right |
|---|---|---|
| Overview | `/api/engagements` | Five severities, critical first. `last_activity: null` reads "No runs yet", never as zeros. No "New engagement" button. |
| Engagement | `/api/engagements/{slug}` | Undecided scope reads "Scope not decided", never "not yet checked". No "Start a job". |
| Target | report | Scope first, exclusions before inclusions. `checked: false` is shown only for items in scope. Addresses from the data are text, not links. |
| Results | report | `scales.matrix` is a real table whose cells filter the list. Filters live in the URL. Classification uses the contract's literals. |
| Evidence | report | Opens on `from_report`. Raw files by kind and count, no reveal button, no file names. |
| Report | report | Document layout, numbered chapters, raw files listed as withheld. No downloads. |

On every page: loading, error, not found and empty states. Nothing refreshes by itself. "As of ‹time›". Never "safe", "clean" or "all clear".

## Done when

- Tests pass for both samples, and for a report in which every section is emptied or missing.
- No raw file name appears on any page.
- Typecheck, contrast and size checks pass on a production build.
- Every page works by keyboard, at 320px and at 400% zoom, in both themes, and has been looked at in a real browser.
- It runs with the network off.
- The native dialog has been tried with a keyboard. The screen reader test is the owner's, and until then it counts as open.
