# Pages: Direction 01, Hold Line

Revision 3. Everything in `‹ ›` is a placeholder. `‹n›` is a count from the backend, `‹level›` is a risk level. Names of severity, confidence and risk are the owner's, used as labels only. No value here is a real result.

In the wireframes, `║` is the hold line. `[Risk n]` is the risk plate (`design-system.md` 4.7). Approval rules are in `direction-01.md`, section 8, and are only referred to here.

## Shared shell

### Cockpit (operator)

```
┌────────────────────────────────────────────────────────────────────────────┐
│ [logo]  ‹engagement› / ‹page›          Live, updated ‹time›   Theme   Help │
├──────────┬───────────────────────────────────────────────────────╥─────────┤
│ Summary  │                                                       ║ ■ ‹n›   │
│ Items    │   RECORD                                              ║ waiting │
│ Live job │                                                       ║         │
│ Waiting n│                                                       ║ [Open]  │
│ Results  │                                                       ║         │
│ Reports  │                                                       ║         │
│ Scope    │                                                       ║         │
└──────────┴───────────────────────────────────────────────────────╨─────────┘
```

- **DOM order:** header, nav, record, hold. Skip links: "Go to record", "Go to waiting requests".
- **Hold:** open on Live job and Approval queue. On other pages it is a 56px rail that the operator can open beside the record. The system never opens it.
- **1024 to 1439px:** nav is a 56px rail. **Below 1024px:** nav is behind a "Menu" button.
- **Below 768px:** the rail becomes a bottom bar, "‹n› waiting. Open", which leads to the Approval queue page.
- **Viewport height under 484px:** nothing is fixed or sticky.

### Document (reviewer on every page, everyone on Reports)

**Origin:** the layout of `direction-02.md`, sections 1, 5, 6, 11 and 14, adapted to the tokens of 01.

```
┌────────────────────────────────────────────────────────────────────────────┐
│ [logo]  ‹engagement› / ‹job›         Read only   As of ‹time›  Theme  Help │
├────────────────┬───────────────────────────────────────────────┬───────────┤
│ Contents       │ ‹job title›                                   │           │
│  Scope         │ Scope in one sentence. Coverage in one.       │           │
│  Coverage      │ Automatic running: off.                       │           │
│  Results ‹n›   │  ‹n›  ‹time›  ‹entry title›                   │ Approved  │
│  Stages        │       ‹text›                                  │ by ‹name› │
│   ‹stage›      │       Evidence: ‹file›                        │ ‹time›    │
│  Decisions ‹n› │                                               │ #‹id›     │
│  Reveals ‹n›   │  ‹n›  ‹time›  ‹entry title›                   │ Denied.   │
│                │       ‹text›                                  │ Not run.  │
└────────────────┴───────────────────────────────────────────────┴───────────┘
```

- **The rule before the margin is neutral,** not the hold line. Everything in a document is already decided.

- The page scrolls. The contents list is sticky. Entries are an ordered list under real headings, each with a stable link.
- **The margin holds decisions:** who, when, request ID, or "Automatic, allowed up to ‹level›". Denied and expired requests are entries too: "Denied. Not run."
- **Changes of automatic running** are entries: who, when, from, to.
- **Long jobs** are split into one page per stage, with a single-page text version for browser find.
- **A job that is still running** is a still copy: "As of ‹time›. The job was still running. This page is not live and cannot stop the job." Newer entries come only with "Load newer entries". The page never refreshes itself. It is a record, not a live view (S19).
- **1280px and up:** as drawn. **900 to 1279px:** contents become a button above the text. **Below 900px:** the decision margin becomes a line under its entry. **Below 480px:** number and time sit above the title.
- The operator can switch any finished job to "Read as document".

| Page | Reviewer view |
|---|---|
| 1 Overview | A list of engagements shared with them, as entries |
| 2 Engagement | Title page: scope, coverage, results, jobs |
| 3 Item detail | One chapter for the item |
| 4 Live job | Replaced by "Job record", as above |
| 5 Approval queue | "Decisions": decided, expired, automatic |
| 6 Results | The same matrix, then entries grouped by severity, with confidence |
| 7 Evidence | Appendix. Report-derived content is shown. Raw files are listed and stay hidden, without a control. |
| 8 Reports | The same page as the operator's |
| 9 Scope | Excluded, then included. No editing. |

---

## 1. Overview

**Purpose:** choose an engagement, and see which one needs attention.

```
┌────────────────────────────────────────────────────────────────────────────┐
│ Engagements                                                                │
│ Find ‹________›                                    Order: Last activity    │
├──────────────┬──────────────┬──────────────────────────────┬─────────┬─────┤
│ Name         │ Job          │ Results by severity          │ In scope│ Last│
│              │              │ critical high medium low info│ checked │     │
├──────────────┼──────────────┼──────────────────────────────┼─────────┼─────┤
│ ‹engagement› │ ■ Waiting ‹n›│ ‹n›      ‹n›   ‹n›   ‹n›  ‹n›│‹n› of ‹n›│‹time›│
│              │              │ Confidence high: ‹n› of ‹n›  │         │     │
│ ‹engagement› │ ● Finished   │ ‹n›      ‹n›   ‹n›   ‹n›  ‹n›│‹n› of ‹n›│‹time›│
│              │              │ Confidence high: ‹n› of ‹n›  │         │     │
│ ‹engagement› │ ○ No jobs    │ Not yet checked              │ None yet│‹time›│
└──────────────┴──────────────┴──────────────────────────────┴─────────┴─────┘
```

- **All five severities,** critical first. Names and gauges are in the column heads. Only a non-zero count under "critical" is a filled block. "Waiting" is a small mark with plain text.
- **The second line says how certain the top is:** "Confidence high: ‹n› of ‹n› critical and high results." Otherwise an uncertain critical result would be the loudest thing here without any hint.
- The order does not change while the page is open: "‹n› updated. Refresh order".
- Below 1024px activity moves under the name. Below 768px each row becomes a labelled block.
- **Read-only phase:** there is no "New engagement" button. Engagements are created the way they are today.
- **Empty:** "No engagements found in the connected data."
- **Not live (phase 1):** job states say "As of ‹time›". The page does not refresh itself. "Waiting" appears only from phase 2.

---

## 2. Engagement

**Purpose:** the state of one engagement, and the place to start a job.

```
┌──────────┬───────────────────────────────────────────────────────╥─────────┐
│ nav      │ ‹engagement›                          [Start a job]   ║ ■ ‹n›   │
│          │ Exclusions always win.  ‹n› rules exclude, ‹n› include║ waiting │
│          ├───────────────────────────┬───────────────────────────╢         │
│          │ Results                   │ Items ‹n›                 ║         │
│          │ ‹gauge› critical    ‹n›   │ ▪ In scope, checked   ‹n› ║         │
│          │    confidence high  ‹n›   │ ┄ In scope, not yet   ‹n› ║         │
│          │ ‹gauge› high        ‹n›   │   checked (‹n› partly)    ║         │
│          │    confidence high  ‹n›   │ ⊘ Out of scope        ‹n› ║         │
│          │ ‹gauge› medium      ‹n›   │   ‹n› excluded            ║         │
│          │ ‹gauge› low         ‹n›   │   ‹n› no rule covers      ║         │
│          │ ‹gauge› info        ‹n›   │ ? Scope not decided   ‹n› ║         │
│          │ ‹n› in-scope items checked│                           ║         │
│          │ ‹n› not yet checked       │                           ║         │
│          ├───────────────────────────┴───────────────────────────╢         │
│          │ Items          In scope | Out of scope | Not decided  ║         │
│          │ ‹item›  ‹type›  ‹scope state, with detail›  ‹n›        ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ Recent jobs    ‹job›  ● Finished  ‹time›  ‹n› decisions ║         │
└──────────┴───────────────────────────────────────────────────────╨─────────┘
```

- Item counts always add up to the total (`design-system.md` 4.6).
- **Start a job** (phase 3) is a page: choose items, choose the job type, check the backend's scope decision, set automatic running, start. Out-of-scope and undecided items are listed with the reason and cannot be chosen. **Automatic running starts at "Off" for every new job** and is never copied from an earlier one.
- **Empty:** "No jobs have run. Nothing has been checked yet."
- **No coverage data:** "No coverage data. These counts may not cover every item." This line stands on every count until the data exists.
- **Disconnected:** "Start a job" is off, with the reason.
- Below 768px the items block comes directly after results.

---

## 3. Item detail

**Purpose:** everything known about one item, and how it became known.

```
┌──────────┬───────────────────────────────────────────────────────╥─────────┐
│ nav      │ Items / ‹item›                                        ║ ■ ‹n›   │
│          │ ┄ In scope by ‹rule›, not yet checked: ‹n› of ‹n› done ║ waiting │
│          │ ‹type›   Found from ‹item› by ‹action #id›             ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ Attributes   Checks   Results   Evidence   Actions    ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ ‹attribute›      ‹value›                 seen ‹time›  ║         │
│          │ ‹attribute›      [redacted]              seen ‹time›  ║         │
│          │ ‹type› ‹n›       Raw file, not shown. Secrets in it   ║         │
│          │                  were not masked.                     ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ ‹kind of check›  Nothing found            ‹time›      ║         │
│          │ ‹kind of check›  Not run: denied, request #‹id›       ║         │
└──────────┴───────────────────────────────────────────────────────╨─────────┘
```

- The header always starts with the scope state in words.
- **Out of scope:** "Out of scope: excluded by ‹rule›. Exclusions always win." or "Out of scope: no rule covers this item." Results from before the exclusion stay readable under "From before this item was excluded".
- **Not decided:** "Scope not decided. No action can be approved for this item."
- Sections on one page, not tabs, so browser find works.
- **Not found:** "This item is not in ‹engagement›."

---

## 4. Live job

**Purpose:** watch one job and decide what may happen next.

**Released only as a whole:** live view, approval and Stop together (S19). If one job cannot be stopped from here, this page is not shown for it. Its record is shown instead: "This job cannot be stopped from here, so it is not shown live and its requests cannot be decided here."

### 1280px and up

```
┌────────────────────────────────────────────────────────────────────────────┐
│ ‹engagement› / ‹job›   ◐ Running                    [Stop job]  Live ‹time› │
├──────────────────────────────────────────────────────╥─────────────────────┤
│ Stage ‹n› of ‹n›: ‹stage›  ‹n› workers             ▾ ║ ■ ‹n›  Automatic: off│ band
├──────────┬───────────────────────────────────────────╫─────────────────────┤
│ nav      │ Graph | Outline   − + Fit   Actions: all  ║ ‹action›  #‹id›     │
│ (56px    │ ┌──────┐ ┌────────────┐     ┌──────┐      ║ Where  ‹item›       │
│  rail)   │ │‹item›├─┤▌Action #‹id›├────┤‹item›│      ║ Scope  In, by ‹rule›│
│          │ └──────┘ │▌Action #‹id›│    └──────┘      ║ [Risk 2 of 5]       │
│          │          └────────────┘      ‹n› new ▸    ║   active_safe       │
│          ├───────────────────────────────────────────╢ Why    ‹reason›     │
│          │ Activity                        ‹n› running║ Effect ‹effect›     │
│          │▌#‹id› ‹action› on ‹item›       Finished   ║ Exact  ‹full text›  │
│          │▌#‹id› ‹action› on ‹item›       Running    ║ If denied ‹effect›  │
│          ├───────────────────────────────────────────╢ Cannot be taken back│
│          │ Log    Find ‹____›   Stage: all           ║ [Deny]   [Approve]  │
│          │ ‹time› ‹text› [redacted]                  ╟─────────────────────┤
│          │ ‹time› Not shown. [Reveal this item]      ║ By set | Each       │
│          │ ‹time› ‹text›                             ■ [Risk 1] ‹action› ‹n›│
│          │ Paused. ‹n› new lines. [Go to latest]     ■ [Risk 3] ‹action› ‹n›│
└──────────┴───────────────────────────────────────────╨─────────────────────┘
```

`▌` is the rust mark of an approved action. `■` at the line is the amber waiting mark. This is the normal state, with automatic running off.

### The band

One row of **44px under the header, across the full width, always reserved.** It never grows and never pushes anything down. Two lines of 13px text fit.

| Part | Normal | Connection or Stop |
|---|---|---|
| **Left, above the record** (630px at 1024, 638px at 960, 578px at 900) | Stage, workers | The message, and at most two buttons. The stage is then in the job details. |
| **Right, above Hold** | Waiting count, "Automatic: ‹state›", and "Turn off" if it is on | Unchanged |

| Case | Text in the band |
|---|---|
| Late | "Last update ‹time›. Checking." |
| Not connected | "Not connected since ‹time›. The job may still be running." |
| Confirming a stop | "Stop this job? Running actions may need time to end." "Keep running", "Confirm stop" |
| Stopping | "Stopping since ‹time›, requested by ‹name›. ‹n› actions still running." |
| Not connected **and** a stop was requested | "Not connected since ‹time›. We do not know if the stop arrived." |

- The header shows only a short state word: "Running", "Stopping", "Not connected".
- If two things are true at once, the band uses the combined sentence. It never shows two messages in turn.
- Nothing is ever placed over a pane, so focus cannot be hidden behind it (WCAG 2.4.11).
- Longer explanations are in the job details, opened with `▾`. A reason from the server that does not fit two lines ends with "Details", which opens the full text there.
- Below 768px, and below 484px height, the band is an ordinary block that grows with its text and scrolls with the page.

### About 960px wide (900 to 1023px)

Bay, graph and log stay visible together. Arithmetic for 960px: 960 − 320 − 2 = **638px** for the record.

```
┌──────────────────────────────────────────────────────────────┐
│ Menu  ‹job›  ◐ Running      [Stop job]          Live ‹time›  │ 48
├──────────────────────────────────────────╥───────────────────┤
│ Stage ‹n› of ‹n›: ‹stage›              ▾ ║ ■ ‹n› Automatic: off│ 44
├──────────────────────────────────────────╫───────────────────┤
│ Graph | Outline (o)   − + Fit            ║ ‹action› #‹id›    │
│                                          ║ Where ‹item›      │
│   graph                                  ║ Scope In, ‹rule›  │ 40%
│                                          ║ [Risk 1 of 5]     │
├──────────────────────────────────────────╢   passive         │
│ Activity: ▌#‹id› ‹action›  Running     ▾ ║ More below ▾      │ 32 to 120
├──────────────────────────────────────────╢ [Deny] [Approve]  │
│ Log    Find                              ╟───────────────────┤
│ ‹time› ‹text›                            ■ [Risk 1] ‹action› │ rest
│ ‹time› ‹text›                            ■ [Risk 3] ‹action› │
└──────────────────────────────────────────╨───────────────────┘
```

**The graph is the default here too. `o` shows the outline, `m` the graph.** The switch in the pane head does the same.

**What the graph can show at this width** (estimate): two to three rows and about two columns at full size. It gives the **overview**: where things are, what is in scope, where something waits. The **outline gives the detail**. Scope edges and waiting marks stay visible at every zoom, at a constant size of at least 12px on screen.

**Heights.** Header 48px and band 44px are fixed, which leaves the viewport height minus 92px.

| Viewport height | Left over | Graph | Activity | Log | Log lines, about |
|---|---|---|---|---|---|
| 900 | 808 | 323 | 120 (head and 3 entries) | 365 | 16 |
| 720 | 628 | 251 | 120 | 257 | 11 |
| 600 | 508 | 203 | 32 (newest entry only) | 273 | 11 |
| 484 | 392 | 200 | 32 | 160 | 6 |

**The same heights hold in every state:** connected, disconnected, confirming a stop, stopping and with a group open. Only text inside the band changes.

| Bay | 1280 × 720 | 960 × 600 |
|---|---|---|
| Waiting list folded, group open (36px) | 592px high, 352px of text | 472px high, 288px of text |

**Order of giving way,** when space gets smaller:

1. Nav moves into the menu (below 1024px).
2. Activity shrinks from three entries to one line (below 680px height).
3. The log drops its line number and stage column. The stage appears as a ruled line when it changes. Text then has about 69 characters a line at 638px.
4. The waiting list shrinks to two rows and "‹n› more". With a group open it is one line, at every size.
5. The graph goes down to 200px, then the log to 160px.
6. Below 484px height the page scrolls, with the same two columns. The bay, graph and log are then no longer all in one view. **This is not a rare case:** a 1920 by 1080 screen at 200% zoom gives about 960 by 455. The owner's condition of three visible panes does not hold there. Everything stays reachable.

The bay **never** gives way while a request is open. It scrolls inside, and the controls stay after the facts.

**Maximise:** `f`, or a button in each pane head, gives graph or log the whole record area. The bay stays. `Escape` restores it.

### Other widths

- **1024 to 1279px:** nav rail, Hold 336px, the log drops the same two columns.
- **768 to 899px:** the bay (320px) beside one pane: Outline, Graph, Activity or Log.
- **320 to 767px:** one column with the same four views, outline first. "Load graph" downloads it on request. The bay is its own page.

### Graph

**Placement**
- Columns by distance from the starting item. The row pitch is 80px. Beside each item there is an **action lane** with three places. The next column starts after the lane.
- **Space is given on demand.** A parent's children start at the first free row below everything already placed in that column. When more children arrive and the next row is taken, they continue in the next free run, joined by a line to the same parent.
- **Groups take only the overflow.** The first 12 children stay visible. From the 13th on, children go into one group node. The system never opens or closes a group and never folds a visible node away.
- A group always shows: number of items, the highest severity with its word, requests waiting, actions, not yet checked, and out of scope.
- **An item found more than once** stays where it was first placed. Other parents are listed in its details, and their lines are drawn only while it is selected.
- The rule must be proven on recorded data before it is built (roadmap 2c). The outline is complete without it.

**Items and actions**

| | Item node | Action node |
|---|---|---|
| Stands for | Something discovered | Something that was run, or approved to run |
| Form | 40px, type icon, scope edge, severity | 24px, the word "Action" or "Automatic", status mark |
| Counted as an item | Yes | **Never** |
| Where | In a column | In the lane of the item it acts on. If it has no item, beside the starting item. |

- **Places in the lane are used in order of arrival.** None is reserved for automatic steps, so no place is empty by default. The third place collects everything that comes later: "‹n› actions".
- **No flood:** if automatic running is on, all automatic steps on one item are one node with a changing count. If one failed, the node says "‹n› failed". A group of approved requests adds at most one node to each item.
- **Filter:** "Actions: all / approved / none". With some hidden: "‹n› action nodes hidden". Hiding does not move anything.
- **Selecting an action** marks the items it found and its entry in Activity, and the other way round.

**What is true at each moment**

| Moment | Node | Activity |
|---|---|---|
| Operator presses Approve | Nothing | Nothing. The bay says "Sending". |
| Server has recorded the approval | Appears, "Not started" | Entry appears. The summary crosses the line. |
| Action starts | "Running" | "Running since ‹time›" |
| New items found | "Finished" | "Finished. ‹n› new items." Items appear as item nodes. |
| Nothing found | "Finished" | "Finished. Nothing new found." The item's check state changes only if the backend says so. |
| Failed | "Failed" | "Failed: ‹reason›." The item stays not yet checked. |
| Automatic step reported | "Automatic ‹n›" appears or counts up | Entry appears or the folded line counts up |

Denied requests get no node and no entry in Activity. They are under "Decided".

**View and growth**
- Pan and zoom belong to the operator. New nodes outside the view are counted at the edge: "‹n› new, right". If a crossing lands on a node outside the view, the edge marker changes and the view does not move.
- "Follow growth" is off by default, and any pan or zoom turns it off.
- "Tidy layout" is the only function that moves nodes. It keeps the selected node in place and offers "Restore previous layout".
- Below 60% zoom, node labels and severity marks are hidden together, so a gauge never stands without its word. **Scope and waiting marks stay at every zoom.** A line above the graph gives the counts by severity, scope and waiting in words.
- Only nodes in view are rendered. Positions and view are kept per job in the browser.

**Empty**
- Before the first discovery: the starting items, if the backend supplies them, and "No items discovered yet. Items, and actions you approve, will appear here."
- No starting items: the sentence alone.

**Keyboard:** one Tab stop. Arrows move between parent, child and siblings. From an item, `Enter` selects it, and the summary lists its actions as links. `+`, `-`, `0` zoom. `Escape` returns to the toolbar.

### Outline (equal to the graph)

A tree table: name, kind (item or action), state, highest severity, results. Actions are rows under their item, and never counted as items.

New rows are **not** inserted while someone may be reading. Every branch, open or closed, shows "‹n› new. Show". The region is introduced with "Items and actions as a list. The graph shows the same information."

### Activity

As in `design-system.md`, section 8. It is the complete list of approved and automatic actions, independent of the graph filter.

### Log

- Follow and pause, "‹n› lines may be missing. Reload this part", and about 5,000 lines in memory (to be tuned).
- Its own Find, because virtualised rows break the browser's. "Open full log as text" gives a plain page.
- **Hidden blocks** keep their place and length in lines: "Not shown, ‹n› lines. This is raw output. Secrets in it were not masked." The same placeholder stands in the full text version. Reveal works per block (`design-system.md`, section 5). **Open for the next critic pass:** raw output is hidden by default. Unless the backend streams the log through the redactor, the whole live log would be hidden.

### Stop job

**The backend does not have this yet.** The owner will have it built, and it ships together with live view and approval. Without it, this page does not ship. The rule that decides between an approval and a stop is contract B in `direction-01.md` 8.12. Focus for every step is in 8.6.

| State | Band | Page |
|---|---|---|
| **Available** | Stage | Normal. "Stop job" is in the header. |
| **Confirming** | "Stop this job? Running actions may need time to end." "Keep running", "Confirm stop" | Nothing moves. The bay stays as it is. "Confirm stop" ignores presses for 300ms. |
| **Requested** | "Stop requested ‹time›. Waiting for the server." | Approve is off at once in this window. Deny stays while the server answers. |
| **Stopping** | "Stopping since ‹time›, requested by ‹name›. ‹n› actions still running." | The server refuses every approval, from any window. See below. |
| **Stopped** | "Stopped at ‹time›." **Only after the server has confirmed that no action is running and none will start.** | Final counts, links to Results and the job record |
| **Not sent** | "Stop could not be sent. The job may still be running." "Try again" | Approve stays off until the operator continues (S17) |
| **Not confirmed** | "We do not know if the stop arrived. Checking." | As above. It is looked up after reconnecting and never sent again without the operator. |
| **Finished first** | "The job finished before it could be stopped." | Normal finished state |
| **Refused** | "The server refused to stop this job: ‹reason›." "Turn off automatic running", if it is on | Approve returns only after "Continue with this request" or opening again |

**While the job winds down**
- Graph, activity and log stay live. The log continues to follow. New items found by actions that are still running still appear.
- The bay keeps its size. A status line takes the place of the control row, at the same height.
- The job details add "Will not start: ‹n› stages". Activity shows which actions are still running.
- There is no progress bar and no estimated time. After one minute the text says "Still stopping. ‹n› actions have not ended."
- **Waiting requests** are retired by the backend: "Not run. Job stopped." The open one gets the same status line.
- **Approved, not started:** "Approved. Not run. Cancelled by stop." Stop wins over an approval that has not started. Until the server reports it: "Approved. Not started. Waiting for the server to confirm that it will not run."
- **Approved and running:** it ends or is interrupted, as the backend reports.
- Items that were not checked say "Not run: job stopped."

**While disconnected:** the button stays, because the server may still answer. If it does not, "Not sent" appears. Nothing is stored to be sent later.

### Other states

| State | What appears |
|---|---|
| Starting | "Starting." The empty states of graph, activity and log |
| Graph is loading | The outline stands in its place, with "Graph is loading". If the operator has started to use the outline, it stays and "Show graph" is offered. |
| No requests | Bay: "Nothing is waiting for you. You decide every action in this job." |
| Automatic running on | Band: "Automatic: up to ‹level›" and "Turn off". Bay, empty: "Nothing is waiting for you. Steps up to ‹level› run without asking." |
| Job blocked by a request | "■ Waiting for you" as job status and in the page title |
| Disconnected | The band, as above. Everything stays readable with its time. Automatic running says "Last known: ‹state›." |
| Connected again | An open, unchanged request shows "Continue with this request". Approve does not return by itself. |
| Finished | "Finished ‹time›." with links. The page does not change by itself. |
| Failed | Which stage, what was complete, what is not yet checked because of it |

---

## 5. Approval queue

**Purpose:** work through decisions with more room, for all running jobs of the engagement. On small screens it is the home of the bay.

```
┌──────────┬──────────────────────╥──────────────────────────────────────────┐
│ nav      │ RECORD               ║ HOLD ■ ‹n›  Automatic: off in all jobs    │
│          │ Activity             ║ By set | Each     │ ‹action›  #‹id›       │
│          │▌#‹id› ‹action›       ║ Order: Arrival    │ Replaces #‹id›:       │
│          │  Running             ║                   │ ‹field› changed       │
│          │▌#‹id› Finished.      ■ [Risk 1] passive  │ Where    ‹item›       │
│          │  Nothing new found.  ║  ‹action›         │ Scope    In, ‹rule›   │
│          │                      ║  ‹n› identical    │ [Risk 3 of 5]         │
│          │                      ║  Review group     │   active_noisy        │
│          │                      ■ [Risk 3]          │   ‹description›       │
│          │                      ║  active_noisy     │ Why      ‹reason›     │
│          │                      ║  ‹action› ‹item›  │ Effect   ‹effect›     │
│          │                      ■ [Risk 4] intrusive│ Exact action          │
│          │                      ║  ‹action› ‹item›  │   ‹complete text›     │
│          │                      ║                   │ If denied ‹effect›    │
│          │                      ║                   │ Cannot be taken back. │
│          │                      ║ Decided ‹n›     ▸ │ [Deny]  [Continue to  │
│          │                      ║                   │          approve]     │
└──────────┴──────────────────────╨───────────────────┴───────────────────────┘
```

Waiting requests are right of the line here too, as everywhere. Widths are in `direction-01.md`, section 5: list 340 or 320px, bay 446 to 642px.

**Confirmation,** below the first controls:

```
│ Approve ‹action› on ‹item›?                         │
│ [Risk 5 of 5] destructive. Cannot be taken back.    │
│ Type the item name: ‹item›  [__________]  (3 steps) │
│ [Go back]                      [Confirm approval]   │
```

Pasting is allowed. The point is to look at the target, not to test memory.

**Confirmation of a group:**

```
│ Approve ‹action› on these ‹n› items?                │
│ [Risk 1 of 5] passive, for all. Cannot be taken back│
│ ‹item›, ‹item›, ‹item› …  (every included item)     │
│ ‹n› of these have not been on screen.               │
│ [Go back]                      [Confirm approval]   │
```

### A group in the bay

All numbers are **estimates from the spec, not measurements**. Text 14/20, member line 28px, no long names.

| | 20 members, passive or active_safe | | 10 members, active_noisy | |
|---|---|---|---|---|
| | 1280 × 720 | 960 × 600 | 1280 × 720 | 960 × 600 |
| Heading, facts, exact action | 350 | 420 | 410 | 480 |
| Members | 560 | 560 | 280 | 280 |
| Notes, decision heading, controls, gaps | 170 | 170 | 170 | 170 |
| **Total height** | **1,080** | **1,150** | **860** | **930** |
| Bay height on Live job | 592 | 472 | 592 | 472 |
| **Screens** | **1.8** | **2.4** | **1.5** | **2.0** |

- **First view at 1280 × 720:** heading, all shared facts, and about the first 7 or 8 members. The second view shows the rest and the controls.
- **First view at 960 × 600:** heading, the shared facts and the first member. The second view shows about 15 members, the third the rest and the controls.
- A count stays at the top edge of the bay while scrolling: "Members ‹n› to ‹n› of 20". Nothing is folded away.
- With more room, on the Approval queue page, long names need fewer second lines.

### Key presses, keyboard only

**Estimates.** They assume that the set is the second row, the list view is "By set", and nothing is left out.

| Step | Keys | Set of 20, level passive or active_safe | Set of 10, active_noisy |
|---|---|---|---|
| To the waiting list | `q` | 1 | 1 |
| To the set | `Down` | 1 | 1 |
| Open the group | `Enter` | 1 | 1 |
| Read all members | `Page Down`, once at 1280 × 720, twice at 960 × 600 | 1 or 2 | 1 or 2 |
| "Go to decision" | `Tab`, `Enter` | 2 | 2 |
| Past Deny, "Continue to approve" | `Tab`, `Tab`, `Enter` | 3 | 3 |
| Past "Go back", "Confirm approval" | `Tab`, `Tab`, `Enter` | 3 | 3 |
| **Total** | | **12 or 13** | **12 or 13** |
| Each further set, with "Open next" | `Tab`, `Enter` replace the first three | 11 or 12 | 11 or 12 |
| *The same requests one at a time* | 3 each, or 9 each | *60* | *90* |
| *Revision 2, for comparison* | | *about 49* | *Not possible* |

- **Leaving out one member** costs more. For the 15th of 20: about 30 in total (`Tab` three times, `Down` 14 times, `Space`, `End`, then on through the controls).
- **On the critic's invented example** of 200 requests: 19 groups at about 12, four intrusive at 9 and one destructive at about 25 give **about 290** key presses, against about 796 without groups.
- **Reading time is the larger cost,** and these numbers do not include it. The owner's real volumes are still needed.

- **Order:** by arrival. "By risk" and "By time left" are applied once. Later arrivals follow under "New since sorting".
- **Groups:** the card in `design-system.md`, section 8. Rules in `direction-01.md` 8.5. Requests that cannot be grouped stand as single rows, and the bay says why.
- **Deny several** (phase 3): a separate mode with checkboxes, a list and one confirmation.
- **After denying:** "Denied. It will not run." and an optional reason.
- **Not confirmed yet:** a list above Waiting, as long as there is one.
- **1024 to 1279px:** the record shrinks to its newest entry above the two columns. **768 to 1023px:** list and bay. **Below 768px:** list page, then bay page, with Deny above Approve and 24px between them. Back returns to the same row.
- **Empty:** "Nothing is waiting." Activity stays visible.
- **Refused, replaced, expired, decided elsewhere, disconnected, stopping:** `direction-01.md` 8.6 to 8.12. A 44px line above the list is reserved for connection messages.
- **Several jobs on one page:** every row names its job, if there is more than one. A set never spans two jobs. The head says "Automatic: off in all jobs" or "on in ‹n› jobs", and an open request shows its own job's setting and whether that job is stopping.
- **A request of a job that cannot be stopped** has no Approve (S19).

---

## 6. Results

**Purpose:** find results and judge them, with evidence one step away.

```
┌──────────┬───────────────────────────────────────────────────────╥─────────┐
│ nav      │ Results ‹n›                                           ║ ■ ‹n›   │
│          │ ‹n› in-scope items checked, ‹n› not yet (‹n› partly)   ║ waiting │
│          ├───────────────────────────────────────────────────────╢         │
│          │ Severity          Confidence                           ║         │
│          │                   high     medium   low      Total     ║         │
│          │ ‹gauge› critical  ‹n›      ‹n›      ‹n›      ‹n›       ║         │
│          │ ‹gauge› high      ‹n›      ‹n›      ‹n›      ‹n›       ║         │
│          │ ‹gauge› medium    ‹n›      ‹n›      ‹n›      ‹n›       ║         │
│          │ ‹gauge› low       ‹n›      ‹n›      ‹n›      ‹n›       ║         │
│          │ ‹gauge› info      ‹n›      ‹n›      ‹n›      ‹n›       ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ Showing severity critical, any confidence.   Clear     ║         │
│          │ ‹gauge› critical  ‹n›      Find ‹________›             ║         │
│          │   ‹title›    ‹item›    Confidence high     ‹n› files   ║         │
│          │   ‹title›    ‹item›    Confidence low      ‹n› files   ║         │
│          │ From items now out of scope  ‹n›                    ▸ ║         │
└──────────┴───────────────────────────────────────────────────────╨─────────┘
```

- **The matrix** is a real table. Each number is a link that filters the list. It always counts all results, whatever filter is active, and the caption says so. Form: `design-system.md`, section 8.
- **Zeros** follow the coverage rules in `design-system.md` 4.6. If nothing is checked, the matrix is replaced by "Not yet checked".
- A column "Not supplied" appears only if results have no confidence value.
- **At 320px** the head shortens nothing: the label column takes about 100px and four number columns about 48px each.
- The list is grouped by severity, critical first, and within it **by confidence, high first**. Other orders are available.
- Filters live in the URL and are written out, with "‹n› hidden by filters."
- Search works on masked content only: "‹n› raw files were not searched."
- **No evidence:** "No evidence attached."
- **Empty, checked:** "No results recorded for the ‹n› items checked. ‹n› items are not yet checked."
- **Empty by filter:** "No results match. ‹n› are hidden by filters." "Clear filters"
- New results wait behind "‹n› new results. Show".

---

## 7. Evidence

**Purpose:** see what supports a result: first what the report says, then the raw files as collected.

```
┌──────────┬────────────────────────┬───────────────────────────────╥─────────┐
│ nav      │ ‹result title›         │ ‹gauge› ‹severity›            ║ ■ ‹n›   │
│          │                        │ Confidence ‹level›            ║ waiting │
│          │ From the report        │ Masked by the redactor        ║         │
│          │ ▸ Summary              │ ‹text› [redacted] ‹text›      ║         │
│          │   Quoted output        │ ‹text›                        ║         │
│          │                        │ [Copy]                        ║         │
│          │ Raw files ‹n›          │                               ║         │
│          │   ‹type› ‹n›  ‹size›   │ Collected by ‹job›,           ║         │
│          │   ‹type› ‹n›  ‹size›   │ stage ‹stage›, ‹time›         ║         │
│          │   not shown            │ ‹n› raw files are not shown.  ║         │
└──────────┴────────────────────────┴───────────────────────────────╨─────────┘
```

**The page is never blank.** It opens on "From the report", which is always there, because every result has report-derived content: at least its title, severity, confidence and text. Raw files follow in their own list and sit behind reveal.

| Part | Source | Operator | Reviewer |
|---|---|---|---|
| **From the report** | Served through the redactor | Shown, with Copy | Shown |
| **Raw files** | Tool output, logs, screenshots, never modified | Listed and hidden. From 1b: "Reveal this item" | Listed and hidden, no control |

Choosing a raw file shows its type, size, time and origin, and: "Not shown. This is a raw file. Secrets in it were not masked."

After "Reveal this item" (release 1b):

```
│ Reveal ‹type› ‹n›?                                                │
│ This file is as collected and may contain secrets.                │
│ If you reveal it, your name, the time and this item are recorded. │
│ Reason (optional) [______________________________]                │
│ [Keep hidden]                              [Reveal and record]    │
```

Then:

```
╔═ Revealed. Raw file, not masked. Recorded as #‹id› at ‹time›. ════╗
║ ‹content›                                          [Hide now]     ║
╚═══════════════════════════════════════════════════════════════════╝
```

How the class is derived, all states, copy, find and export: `design-system.md`, section 5. Here the double frame is only the 2px frame of the revealed state, not the hold line.

| Type of raw file, once revealed | View |
|---|---|
| Text | Mono with line numbers |
| Structured data | A tree that can be folded, and "Show as text" |
| Screenshot | Fitted or actual size. Alternative text: type, number, item, time, and that the content is not described. |
| Unknown | Type, size, time. No preview. |

- Raw files have no Copy and no Download, revealed or not.
- **No raw files:** "No raw files are attached to this result." The report part stays.
- Evidence is untrusted content: shown as text or image, never run.
- Large files: "Showing the first ‹n› of ‹n› lines." Missing file: "This file is listed but could not be read."
- **Reveals ‹n›**, below the files (1b), lists who revealed which item and when.
- Below 768px the list becomes a select, with "From the report" chosen first.

---

## 8. Reports

**Purpose:** read, export and compare. **This page uses the document layout for everyone** (from Direction 02).

```
┌────────────────┬───────────────────────────────────────────────┬───────────┐
│ Contents       │ Report on ‹job›            Report | Compare   │           │
│  1 Scope       │ Download [Markdown] [HTML] [JSON]             │           │
│  2 Coverage    │                                               │           │
│  3 Results ‹n› │ 1  Scope                                      │           │
│  4 Decisions   │    Exclusions always win. Excluded: ‹rule›    │           │
│  5 Withheld ‹n›│ 2  Coverage                                   │           │
│                │    ‹n› checked, ‹n› not yet, ‹n› out of scope │           │
│ Include        │ 3  Results                                    │           │
│  [x] Coverage  │    ‹matrix: severity by confidence›           │           │
│  [x] Decisions │    ‹n›  ‹gauge› critical  ‹title›             │ From      │
│                │         Confidence high                       │ action    │
│                │         ‹text›   Evidence: ‹file›             │ #‹id›     │
│                │ 4  Decisions. Automatic running: ‹state›      │           │
│                │ 5  Withheld: ‹n› raw files, listed            │           │
│                │    without their content                      │           │
└────────────────┴───────────────────────────────────────────────┴───────────┘
```

- **Confidence stands under the title of every result,** and the matrix opens the results chapter. Both are in the downloaded files.

- Coverage can be left out only with the line "Coverage was left out of this report."
- **The report is served through the redactor. Raw files cannot be included,** not even after a reveal. The list gives type, item and number, never content. "Reveals" are listed under Decisions.
- The file comes from the backend and holds the same text as the page. Reports may be read while a request waits: the operator keeps the rail at the edge.
- **Compare:** two jobs, as entries grouped by change. A result found only in the first job is split into "Checked again, not found" and "Not checked in the second job". The word "fixed" is never used. Differences in scope and coverage come first. **A change of severity or confidence is an entry of its own:** "Confidence was low, is now high." It is not called better or worse.
- **Empty:** "No finished jobs to report on." **Error:** "The report could not be created: ‹reason›."
- **Reviewer:** reads and compares. **Downloads are off for reviewers in the first release** (owner's decision): the buttons are absent, and the server refuses.

---

## 9. Scope and settings

**Purpose:** see and change what is allowed.

```
┌──────────┬───────────────────────────────────────────────────────╥─────────┐
│ nav      │ Scope              Settings                           ║ ■ ‹n›   │
│          │ Exclusions always win.                                ║ waiting │
│          ├───────────────────────────────────────────────────────╢         │
│          │ ⊘ Excluded by rule ‹n›                  [Add]         ║         │
│          │   ‹rule›     ‹note›     ‹n› items                     ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ ▪ Included by rule ‹n›                  [Add]         ║         │
│          │   ‹rule›     ‹note›     ‹n› items, ‹n› excluded above ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ ⊘ No rule covers ‹n› items. They are out of scope.  ▸ ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ Check an item ‹______________›          [Check]       ║         │
│          │ ‹item›: Out of scope, excluded by ‹rule›. ‹rule› also ║         │
│          │ includes it, but exclusions win.                      ║         │
│          ├───────────────────────────────────────────────────────╢         │
│          │ Automatic running                                     ║         │
│          │ This engagement allows   (o) Off  ( ) Up to passive   ║         │
│          │   ( ) Up to active_safe  ( ) Up to active_noisy       ║         │
│          │ Job ‹job›                (o) Off                      ║         │
│          │ What applies now         Off. You decide every action.║         │
│          │ Intrusive and destructive actions always need your    ║         │
│          │ decision.                                             ║         │
└──────────┴───────────────────────────────────────────────────────╨─────────┘
```

**Automatic running** (phase 2). Rules: `direction-01.md` 8.11.

| Change | What happens |
|---|---|
| Ceiling or job raised | Confirmation: "Steps up to ‹level› will run in ‹job› without asking you. The ‹n› requests waiting now still need your decision." "Keep as it is", "Allow". If the ceiling is raised, no job changes. |
| Ceiling lowered during a job | No confirmation. "‹job› was lowered to ‹level› as well. ‹n› steps that had not started now wait for you. ‹n› running steps were not cut off." |
| Job lowered or turned off | No confirmation, also from the live page. The same report. |
| Not confirmed by the server | The old state stays, with "Not changed" or "We do not know if this arrived. Checking." |
| Not connected | "Last known: ‹state›." Controls off. |
| Not supported by the backend | "Automatic: off", without controls, and only if the server confirms that nothing runs without a decision. Otherwise "Automatic: not known. Steps may run without asking." |

Reviewers see the ceiling and each job's history of changes, without controls.

- **Answers of "Check an item",** always from the backend: in scope by ‹rule›. Out of scope, excluded by ‹rule›. Out of scope, no rule covers it. Scope not decided, so no action can be approved.
- **Editing** collects changes in a draft. "Review changes" shows the backend's preview: "‹n› items would move out of scope". Saving applies all or nothing.
- **Removing an exclusion** needs its own confirmation that names the rule.
- **During a running job** the page says whether a change applies now or to the next job (open question). If it applies now, affected requests are replaced, because their scope decision changed (S3).
- **Settings:** theme, row density, shortcuts (off, or reassigned), announcements and their interval, desktop notification with a count only, reduced motion, and the table of the five risk levels with their steps and group limits, which is shown but not editable.
- **Empty:** "Nothing is in scope. Jobs cannot start until something is included."
- **Error on save:** nothing is applied, and the draft is kept.
- **Disconnected:** reading only.
