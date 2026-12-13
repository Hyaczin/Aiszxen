# Decision: Aiszxen Engagement Dashboard

- **Date:** 2026-12-12
- **Decided by:** owner
- **Direction:** 01, Hold Line, with the document-style layout of 02, The Register, for the Reports page and the read-only reviewer views.
- **Next:** spec revision only. Implementation has not been approved.

## Owner's conditions for the revision

1. A changed request is a new request. The old card is retired and the new one must be opened. No timed re-enable.
2. Approved and automatic actions land visibly on the live job page: in the discovery graph and in an activity stream.
3. Every item has one of three scope states: out of scope (no rule covers it, or a rule excludes it); in scope, not yet checked; in scope, checked. Exclusions always win.
4. Content with unconfirmed redaction is hidden by default. The operator may reveal it per item, deliberately, and the reveal is recorded. Reviewers never can.
5. Approve and deny work with standard screen-reader and keyboard activation, announce their state and move focus predictably.
6. Stop job depends on backend support. It has available, stopping and stopped states and a confirm step, and is not shown as instantaneous.
7. Identical actions (same type, same risk level) may be reviewed as a fixed, enumerated group. Never an open-ended "approve all".
8. At about 960px the approval bay, graph and log are visible together.
9. "Waiting" and severity never have the same visual weight. Changed tokens get recomputed contrast.

## Still open

The backend's real risk and severity names, expiry behaviour, the effect of a denial, take-back support, reviewer copy and export rights, and expected volumes.

# Owner's answers after revision 2 (2026-12-12)

These replace the matching items under "Still open" above.

1. **Changed requests:** supported by the backend. Each action instance and each approval has its own ID. A changed action is a new instance with a new ID.
2. **Stop:** not available yet. It will be built in the backend and ships together with the live and approval phase. Approvals do not ship without Stop. "Stopped" shows only after the server confirms the job is fully wound down.
3. **Names, low to high**
   - Severity of results: info, low, medium, high, critical.
   - Confidence of results: low, medium, high. Results are a severity by confidence matrix.
   - Risk of proposed actions: passive, active_safe, active_noisy, intrusive, destructive.
4. **Automatic running:** nothing runs automatically by default. Every action is decided by the operator. The operator may enable automatic running up to active_noisy. Intrusive and destructive are never automatic. Grouped review is therefore essential, not optional.
5. **Risk and severity are different scales** and need distinct visual languages. This is separate from the difference between "Waiting" and severity.
6. **Groups:** the tighter limits are accepted. A group never contains anything of higher risk than its stated level.
7. **Automatic steps** combined into one counted graph node: approved.
8. **Traceability:** "original / no source" entries are accepted. Consider a retro note after shipping.
9. **Live page size:** 250KB against an estimate of 247KB is tight. Keep headroom. The graph component is the main risk.

**Status:** the owner will decide on the spec after a second critic pass. Not yet approved.

Still open: expiry behaviour, the effect of a denial, take-back support, reviewer copy and export rights, and expected volumes.

# Owner's decisions, round 2 (2026-12-12)

1. **Risk mapping accepted.** It replaces the "lowest approvable risk level" rule everywhere.

   | Risk level | Steps to approve | Group | May run automatically |
   |---|---|---|---|
   | passive | 1 | up to 20 | if enabled |
   | active_safe | 1 | up to 20 | if enabled |
   | active_noisy | 2 | up to 10 | if enabled |
   | intrusive | 2 | never | never |
   | destructive | 3, with typing | never | never |
   | missing or unknown | 3, with typing | never | never |

   The 1 to 5 risk plate must be labelled so that it unmistakably means risk, not severity.
2. **Automatic running** is set per job and starts at off for every new job. It can narrow the engagement's configured ceiling, never exceed it, and never covers intrusive or destructive.
3. **No live watching before Stop exists.** Live view, approvals and Stop ship together.
4. **At about 960px** the graph stays the default view, with the outline one key away.
5. **Safety-critical, constrain the backend:**
   - Grouping identity uses the true underlying values, never the redacted or displayed text. Different hidden values that mask to the same text never group together.
   - While a job is stopping, the server refuses new approvals. Page space is reserved and focus is defined for that state.
   - After a reveal, Approve waits for the operator to continue explicitly. No timer re-enables it.
6. **All 19 edits (E1 to E19)** in `critique-r2.md` are to be made on this basis.
7. **Order:** the read-only phase is built first. The live and approval phase needs one more critic pass on the grouped-review rework before it is built.

**Status:** revision 3 requested. Implementation not yet approved.

# Owner's approval, round 3 (2026-12-12)

- **Approved:** foundations (phase 0) and the read-only phase only, on the revision 3 spec.
- **Not approved:** the live and approval phase. It still needs Stop in the backend and one more critic pass.
- **Native dialogs:** on trial, reversible after screen-reader testing.
- **Reviewer downloads:** off for the first release.
- **"New engagement":** removed from the read-only Overview.
- **Redaction status, required edit before building:** the backend does not provide a status per file, field or log block, and will not for v1. Redaction is a transform: report-derived content is already masked, raw evidence files are never modified. The dashboard derives the status:
  - content served through the redactor is shown (results and report views)
  - raw evidence files (tool output, logs, screenshots) are unconfirmed: hidden by default, with the operator's logged reveal
- The Evidence page is never blank. Report-derived content shows, raw files sit behind reveal.

# Owner's approval, round 4 (2026-12-13)

- **Approved for building:** the live and approval phase, including starting jobs, approving actions and Stop. Given in the build session, after being told that the critic pass on grouped review was still open.
- **Not covered by this approval:** releasing it. The release gate in `roadmap.md`, phase 2, still applies.

# Owner's approval, round 5 (2026-12-13)

- **Approved, after being built:** the management forms (engagements, targets and scope), the read-only live console, classifying results, run history, comparing runs, and showing where report files are. Given in the build session.
- **"New engagement" is back.** This replaces its removal in round 3.
- **Told before approving:** the console, approvals and Stop have never run on a real job, and the critic pass, reading test and screen-reader test are still open.
- **Not covered by this approval:** releasing it. The release gate in `roadmap.md`, phase 2, still applies.
