# Build brief: Aiszxen dashboard — management forms + live output console

**Status: ready to build, 2026-12-13.** Backend is implemented, tested and pushed. This brief adds the
write/management UI (CLI/GUI parity) and the in-browser output console to the already-built app. It
does **not** change any read-only or live-view page already shipped.

## Rules from the owner (unchanged)

- **Do not read the engine source.** Read only this folder and `../design/proposals/`.
- `contract/API-CONTRACT.md` is the source of truth. If a field is missing, do not invent it — add it to
  "Contract gaps" in `../design/proposals/handoff.md`.
- npm is approved in this folder only, install scripts off. Do not commit or push unless asked.
- Keep the design system: tokens only, no hand-typed colour; both themes; keyboard; 320px and 400% zoom;
  never the words "safe", "clean" or "all clear".
- Redaction is done server-side. Render text as received; never parse content for secrets, never add a
  reveal control here.

## Read first

1. `contract/API-CONTRACT.md` → **"Management phase"** section (the 8 POST endpoints) and the
   **`/api/tasks/{id}/console`** entry under "Live phase".
2. The existing live-view code you built (start form, approvals, Stop, `/events` poller) — the console
   reuses that poller pattern; the management forms reuse your existing form/dialog patterns.

The guiding principle for everything here: **the GUI does what the terminal does; neither replaces the
other.** Each endpoint already calls the same engine path as its CLI command, so the UI only has to
render the form and the result honestly.

## A. Management forms (parity: engagements, targets, scope)

| Where | Affordance | Endpoint | Must be right |
|---|---|---|---|
| Overview | **New engagement** button → form | `POST /api/engagements` | Fields: `slug` (required), `name`, `description`, `authorisation_ref`, `valid_from`, `valid_until`. On 409 show `detail` verbatim (duplicate slug, bad dates). On success go to the engagement. *(This button was absent in the read-only phase; it is approved now.)* |
| Engagement | **Edit** → form | `POST /api/engagements/{slug}` | Same fields + `max_safety`; omitted field = unchanged; a `clear` list blanks a date or the safety ceiling. |
| Engagement | **Add target** → form | `POST /api/engagements/{slug}/targets` | Fields: `target` (required), `add_to_scope`, `resolve`, `notes`. If the backend answers **409 "out of scope"**, do **not** auto-retry — show the detail and offer an explicit "add this target to scope" choice (sets `add_to_scope: true`, mirroring `target add --scope`). |
| Engagement | **Archive** per target | `POST /api/engagements/{slug}/targets/archive` | Native confirm first. Archive is reversible; there is **no purge** control (purge stays CLI-only). |
| Engagement | **Re-pin** per target (optional) | `POST /api/engagements/{slug}/targets/repin` | Fields: `target`, `ip`. |
| Engagement | **Scope editor** | `POST .../scope`, `.../scope/remove` | Add rule: `value`, `exclude?`, `note?`. Remove rule: `value`, `exclude?`. Show include and exclude rules distinctly; exclusions read before inclusions, as on the read-only page. |
| Engagement | **Check scope** box | `POST .../scope/check` | Read-only preview: `value`, `resolve?` → shows `in_scope` + `reasons`. Makes **no** change. Use it to preview before adding a target or rule. Never present the result as permission to act. |

### Authorisation reference
It is a **plain field**, set here exactly as in the terminal — no extra gate, no attestation. Do not
imply in copy that filling it "authorises" anything; the engine's own validity/authorisation checks still
decide whether an intrusive run may start. (The owner's words: "same as the terminal.")

### Errors, everywhere
`404 {error:"not_found"}` → the engagement doesn't exist. `409 {error:"conflict", detail}` → an engine
refusal; show `detail`. Never swallow a 409 or retry it silently.

## B. Live output console (terminal-in-the-browser)

On the live job page, add a **console pane** beside the existing graph/log:

- Polls `GET /api/tasks/{id}/console?after=<cursor>&limit=<=500` with the **same poller** you use for
  `/events`. Append `lines`; advance `cursor`. Poll only while the task is non-terminal; stop when it is.
- Each line is `{ id, ts, stream, text }`. Monospace. Style by `stream`:
  - `system` — dim (task created / stop requested).
  - `log` — normal (the verbatim narration the CLI prints).
  - `cmd` — accent; keep the leading `$ ` (this is *what is being run*).
  - `result` — muted; use the severity-neutral palette, not green/red "all clear" language. `-> ok exit 0 1.2s` is fine; do not relabel it "passed/clean".
- **Auto-scroll** to the newest line, unless the user has scrolled up — then hold position and show a
  "jump to latest" affordance. Respect reduced-motion (no smooth-scroll animation then).
- **Read-only. There is no input box and no way to type a command** — the console is a view of the run,
  never an input to it. (An interactive shell would be remote code execution past the approval gate;
  it is deliberately not built.)
- Raw tool stdout/stderr is **not** in this stream by design — it is file evidence behind the reveal
  flow. Do not try to fetch or show it here.

### The start form ("start the pentest with the approved IP/scope box")
The start form already exists (`POST /api/tasks` with `engagement, target, goal, objective?, mode?`).
For this phase: make sure its **objective** selector offers the engine's objectives including `full`
(see the contract's live-phase enum vocabulary — do not hard-code a list the contract doesn't give), and
that before launch it shows the chosen **target and its scope state** (reuse the scope info already on the
engagement/target page; or the `/scope/check` box) so the operator confirms what they're aiming at. After
Start, the console streams that run.

## Done when

- Create/edit engagement, add/archive/re-pin target, add/remove/check scope all work against a **real
  local backend** (`python pentest.py dashboard`), including the out-of-scope-target 409 path and its
  "add to scope" remedy.
- The console streams a live run, styles the four `stream` kinds, auto-scrolls with a jump-to-latest, has
  **no input affordance**, and shows the `$` command lines.
- 409 and 404 are surfaced (never swallowed); no raw file name or raw stdout appears anywhere.
- Typecheck, contrast and size checks pass on a production build; keyboard, 320px, 400% zoom, both themes.
- The screen-reader pass remains the owner's and counts as open until done.
