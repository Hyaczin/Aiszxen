# Handoff: design-critic · Aiszxen Engagement Dashboard, CRITIQUE second pass · 2026-12-12

- **Status:** REVIEW_REQUIRED
- **Objective:** check revision 2 of Direction 01 against the owner's decisions and new answers
- **Confidence:** medium. High on contradictions, contract gaps and layout arithmetic. Lower on group behaviour and sizes, which are estimates until tested.

## Done

- **Recommendation: approve with listed edits.** Five before phase 1, fourteen before the live and approval phase.
- Verdict on the earlier blockers: B1 to B5 resolved on paper, B6 partly.
- Six new blockers (R1 to R6), nine major issues (M1 to M9), eleven minor ones. Each is tagged as a defect in revision 2 or as required by the new answers.
- A proposal for steps and groups for the five risk levels

## Files created or changed

- `D:\Aiszxen\design\proposals\critique-r2.md` (new)
- `D:\Aiszxen\design\proposals\handoff-critic-r2.md` (new)

`critique.md`, `handoff-critic.md`, `decision.md`, the director's files and Lithic were not changed. No implementation code was written.

## Key findings

- Grouped review is now the main path, and the rules do not fit it. Only passive could be grouped for certain, and by keyboard a group of 20 takes about 49 key presses against 60 for single approvals (estimate).
- Risk has three bars for five levels, and the bars resemble the severity gauge.
- There is no setting or display for automatic running, and the default texts assume that it is on.
- Three passages still allow approval to ship without Stop.
- Results need a severity by confidence matrix.
- Defects to fix regardless of the new answers: Approve appears on a timer after a reveal, the server is not required to refuse approvals during a stop, and the Stop panel and disconnected band have no reserved space.

## Evidence (what was actually read or run)

**Read boundary, set by the owner:** in `D:\Aiszxen` only `design\proposals\` was read or listed. `design\project-brief.md` was not opened.

**Read for this pass:** `decision.md`, `direction-01.md`, `design-system.md`, `design-tokens.json`, `pages.md`, `motion-spec.md`, `tech-and-budget.md`, `roadmap.md`, `traceability.md`, `handoff.md`, all in full. No Lithic note was opened again. The citation check uses the reading from the first pass.

**Run:** nothing.

## Assumptions

- The orchestrator's check of the tokens and the 164 ratios is correct.
- The example of 200 requests is invented, to compare the rules. It is not a forecast.

## Limitations / not covered

- No render, screen reader, real data or bundle was available.
- Heights, key presses and sizes are estimates.

## Open questions for the user

1. Can active_noisy be grouped, and up to how many?
2. Is automatic running set per job, and does it start at off each time?
3. May the watching part be released before Stop exists?
4. How many requests, and how many identical ones, does a job produce?
5. What is the pass mark for the reading test?

The full list is in `critique-r2.md`.

## Recommended next step

The owner decides the mapping table and approves the spec with the listed edits. The director makes edits E1 to E5 before phase 1 and E6 to E19 before phase 2. A short check of the group flow, the automatic setting and Stop follows before 2b starts.
