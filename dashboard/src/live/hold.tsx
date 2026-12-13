import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import { Literal } from "../components/marks";
import { list, plural, text } from "../format";
import { announceIntervalMs } from "../styles/tokens";
import { useAnnounce } from "./announce";
import { Bay, type Decided, type Opened } from "./bay";
import { Risk, whyNotGrouped } from "./risk";
import { automaticRisks, inScope, type ApprovalGroup, type Member } from "./types";
import type { Live } from "./use-task";

interface Row {
  key: string;
  group: ApprovalGroup;
  members: Member[];
  grouped: boolean;
  why?: string;
}

/** One row for each set the server grouped, and one for each request that is decided alone. */
export function queueRows(groups: ApprovalGroup[], each: boolean): Row[] {
  return groups.flatMap((group): Row[] => {
    const members = list(group.members);
    const why = whyNotGrouped(group, members)
      ?? (members.some(inScope) ? undefined : "None of these targets is known to be in scope, so they can only be denied, one at a time.");
    if (!each && !why && members.length > 1) return [{ key: members[0]!.intent_id, group, members, grouped: true }];
    return members.map((m) => ({ key: m.intent_id, group, members: [m], grouped: false, why: members.length > 1 ? why : undefined }));
  });
}

export function Hold({ taskId, live, blocked, onDecided }: {
  taskId: string;
  live: Live;
  blocked: string | undefined;
  onDecided: (decided: Decided, from: HTMLElement | null) => void;
}) {
  const announce = useAnnounce();
  const [each, setEach] = useState(false);
  const [opened, setOpened] = useState<Opened>();
  // While something is open, the waiting list is one line, so the request has the room.
  const [unfolded, setUnfolded] = useState(false);
  const [decided, setDecided] = useState<Member[]>();
  const [focused, setFocused] = useState<Row>();
  const title = useRef<HTMLHeadingElement>(null);
  const queue = useRef<HTMLUListElement>(null);
  const opens = useRef(0);
  const arrival = useRef(new Map<string, number>());

  const groups = list(live.approvals?.groups);
  const automatic = automaticRisks(live.task);
  const total = groups.reduce((n, g) => n + list(g.members).length, 0);

  // Rows stand in the order in which their oldest request was first seen. New ones go to the end (S2).
  for (const g of groups) for (const m of list(g.members)) if (!arrival.current.has(m.intent_id)) arrival.current.set(m.intent_id, arrival.current.size);
  const place = (row: Row) => Math.min(...row.members.map((m) => arrival.current.get(m.intent_id)!));
  const rows = queueRows(groups, each).sort((a, b) => place(a) - place(b));
  // After a decision, what was left out of the group is waiting like everything else.
  const openIds = new Set((decided ?? opened?.members ?? []).map((m) => m.intent_id));
  const others = rows.filter((r) => !r.members.some((m) => openIds.has(m.intent_id)));
  // A row that has the focus stays until the focus leaves it, and says why it is dead.
  const dead = focused && !rows.some((r) => r.key === focused.key) ? focused : undefined;
  const shown = dead ? [...rows, dead] : rows;

  // Arrivals are announced at most every 20 seconds, and not while a request is open (8.7).
  const told = useRef<{ ids: Set<string>; at: number }>(undefined);
  useEffect(() => {
    if (!live.approvals) return;
    const ids = new Set(list(live.approvals.groups).flatMap((g) => list(g.members).map((m) => m.intent_id)));
    const before = told.current;
    if (before && (opened || performance.now() - before.at < announceIntervalMs)) return;
    const fresh = [...ids].filter((i) => !before?.ids.has(i)).length;
    if (!before) told.current = { ids, at: -Infinity };
    else if (fresh) {
      told.current = { ids, at: performance.now() };
      announce(`${plural(fresh, "new request")}. ${ids.size} waiting.`);
    }
  }, [live.approvals, opened, announce]);

  const open = (row: Row | undefined) => {
    if (!row) return;
    setDecided(undefined);
    setUnfolded(false);
    setOpened({ n: ++opens.current, group: row.group, members: row.members, grouped: row.grouped, why: row.why });
  };
  const openAgain = (ids: string[]) => {
    const row = rows.find((r) => r.members.some((m) => ids.includes(m.intent_id)));
    if (!row) return announce("This request is no longer waiting.");
    const members = row.members.filter((m) => ids.includes(m.intent_id));
    open({ ...row, members, grouped: row.grouped && members.length > 1 });
  };
  const close = () => {
    const key = opened?.members[0]?.intent_id;
    flushSync(() => {
      setOpened(undefined);
      setDecided(undefined);
    });
    const row = [...(queue.current?.querySelectorAll<HTMLElement>("button") ?? [])].find((b) => b.dataset.key === key);
    (row ?? title.current)?.focus();
  };
  const move = (e: KeyboardEvent) => {
    const buttons = [...(queue.current?.querySelectorAll<HTMLElement>("button") ?? [])];
    const at = buttons.indexOf(document.activeElement as HTMLElement);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: buttons.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    buttons[Math.max(0, Math.min(to, buttons.length - 1))]?.focus();
  };
  const folded = !!opened && !unfolded;
  const stop = shown.find((r) => r.key === focused?.key)?.key ?? shown[0]?.key;

  return (
    <aside className="hold" id="hold" tabIndex={-1} aria-label="Hold">
      {opened ? (
        <Bay key={opened.n} taskId={taskId} opened={opened} approvals={live.approvals} asked={live.asked} blocked={blocked}
          next={others.reduce((n, r) => n + r.members.length, 0)} onOpenAgain={openAgain} onOpenNext={() => open(others[0])} onClose={close}
          onDecided={(d, from) => { setDecided(d.members); onDecided(d, from); }} onSent={live.poll} />
      ) : (
        <div className="bay-empty">
          {!live.approvals ? <p className="empty">Not loaded yet.</p>
            : total ? <><p>{plural(total, "request")} waiting.</p><button type="button" onClick={() => open(rows[0])}>Open the oldest</button></>
            : <p className="empty">Nothing is waiting for you.{automatic && !automatic.length && " You decide every action in this job."}</p>}
        </div>
      )}
      <section className="queue" aria-labelledby="queue-title">
        <div className="pane-head">
          <h2 id="queue-title" ref={title} tabIndex={-1}>Waiting <span className="count">{live.approvals ? total : ""}</span></h2>
          {opened && <button type="button" className="plain" aria-expanded={unfolded} onClick={() => setUnfolded(!unfolded)}>{unfolded ? "Hide the list" : "Show the list"}</button>}
          <div className="switch" hidden={folded}>
            <button type="button" aria-pressed={!each} onClick={() => setEach(false)}>By set</button>
            <button type="button" aria-pressed={each} onClick={() => setEach(true)}>Each request</button>
          </div>
        </div>
        {shown.length > 0 && !folded && (
          <ul ref={queue} onKeyDown={move}>
            {shown.map((r) => {
              const outside = r.grouped ? r.members.filter((m) => !inScope(m)).length : 0;
              const isOpen = r.members.some((m) => openIds.has(m.intent_id));
              const type = text(r.group.type) || "Action without a type";
              const where = r.grouped ? `${r.members.length} requests` : text(r.members[0]!.target) || "no single target";
              return (
                <li key={r.key}>
                  <button type="button" data-key={r.key} tabIndex={r.key === stop ? 0 : -1} aria-disabled={r === dead} aria-current={isOpen || undefined}
                    onFocus={() => setFocused(r)} onBlur={() => setFocused(undefined)} onClick={() => r !== dead && open(r)}>
                    <span className="waiting-mark" aria-hidden="true" />
                    <span>
                      <Literal value={type} />{" "}
                      {r === dead ? <span className="sub">No longer waiting.</span>
                        : <><span className="sub">{r.grouped ? `${r.members.length} requests${outside ? `, ${outside} not in scope` : ""}. Review group` : <Literal value={where} />}</span><Risk value={r.group.risk} /></>}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </aside>
  );
}
