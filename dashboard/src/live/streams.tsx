import { memo, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Literal, Text } from "../components/marks";
import { plural, text } from "../format";
import type { TaskEvent } from "./types";

/** What is known about one action: from its decision, its request, or its node in the graph. */
export interface Action {
  name?: string;
  target?: string;
  approvedBy?: string;
}
export const clock = (ts: string | undefined) => (ts && !Number.isNaN(Date.parse(ts)) ? new Date(ts).toISOString().slice(11, 19) : text(ts));

const WORDS: Record<string, string> = {
  "intent.approved": "Approved. Not started", "intent.running": "Running", "intent.completed": "Finished", "intent.failed": "Failed", "intent.cancelled": "Not run. Cancelled",
};
/** Events that change where an action stands. Only actions that were approved or that started are listed. */
const STANDING = [...Object.keys(WORDS), "intent.proposed", "intent.pending_approval", "intent.denied", "intent.superseded"];
const STARTED = ["intent.running", "intent.completed", "intent.failed"];

/** One entry for each action. Its place never changes, its word does. */
export function Activity({ events, actions, ended, ref }: { events: TaskEvent[]; actions: ReadonlyMap<string, Action>; ended: boolean; ref: React.Ref<HTMLElement> }) {
  const entries = useMemo(() => {
    const all = new Map<string, { last?: TaskEvent; started?: boolean }>();
    for (const e of events) {
      if (!e.intent_id || !STANDING.includes(e.event ?? "")) continue;
      const before = all.get(e.intent_id);
      const started = before?.started || STARTED.includes(e.event!);
      // Deleting first would move it. A map keeps the first place.
      all.set(e.intent_id, { last: e, started });
    }
    for (const [id, a] of actions) if (a.approvedBy && !all.has(id)) all.set(id, {});
    return [...all].filter(([id, e]) => e.started || actions.get(id)?.approvedBy);
  }, [events, actions]);
  const box = useRef<HTMLDivElement>(null);
  const count = entries.length;
  useLayoutEffect(() => {
    const el = box.current;
    if (el && !el.contains(document.activeElement) && !el.matches(":hover")) el.scrollTop = el.scrollHeight;
  }, [count]);
  return (
    <section className="pane activity" aria-labelledby="activity-title" ref={ref}>
      <div className="pane-head"><h2 id="activity-title">Activity</h2><span className="note">{count > 0 && plural(count, "action")}</span></div>
      <div className="pane-body" ref={box} tabIndex={0} role="region" aria-label="Actions of this job">
        {!count ? <p className="empty">No actions yet. Actions you approve will appear here. So will steps that run without asking.</p> : (
          <ol>
            {entries.map(([id, { last, started }]) => {
              const a = actions.get(id);
              const word = WORDS[last?.event ?? ""] ?? (a?.approvedBy ? "Approved. Not started" : "Outcome not known");
              return (
                <li key={id} className={a?.approvedBy ? "crossed" : undefined}>
                  <span className="mono">#{id}</span> {a?.name ? <Literal value={a.name} /> : "Action"}{a?.target && <> on <Literal value={a.target} /></>}.{" "}
                  <strong>{word}{ended && started && last?.event === "intent.running" && ", no end reported"}.</strong>{" "}
                  {last?.message && STARTED.includes(last.event ?? "") && <><Text value={last.message} /> </>}
                  <span className="note">{a?.approvedBy ? <>Approved by <Text value={a.approvedBy} />. </> : "Automatic. "}{clock(last?.ts)}</span>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}

export const LogLine = memo(function LogLine({ e }: { e: TaskEvent }) {
  const context = e.context && typeof e.context === "object" && Object.keys(e.context).length ? e.context : undefined;
  return (
    <li>
      <span className="note">{clock(e.ts)}</span>{" "}
      {e.level && e.level.toLowerCase() !== "info" && <><strong><Literal value={e.level} /></strong>{" "}</>}
      <Literal value={e.event} /> <Text value={e.message} />
      {context && <details><summary>Details</summary><Literal value={context} /></details>}
    </li>
  );
});

const SHOWN = 500;
interface Following<T> {
  /** Also the name of the view in the switch, in small letters. */
  name: string;
  label: string;
  items: T[];
  dropped: boolean;
  empty: string;
  line: (item: T) => ReactNode;
  tabs: { view: string; views: string[]; onView: (view: string) => void };
  head?: ReactNode;
  /**
   * The words of an item to search in. With it there is a search field, and focus pauses too. Without it
   * only scrolling up pauses, and scrolling back to the end follows again.
   */
  words?: (item: T) => string;
}
/** Follows its end until someone looks at an earlier part. Then nothing in it moves until they ask for the latest. */
export function Follow<T extends { id: number }>({ name, label, items, dropped, empty, line, tabs, head, words }: Following<T>) {
  const [find, setFind] = useState("");
  const [shown, setShown] = useState(SHOWN);
  const [paused, setPaused] = useState<T[]>();
  const [was, setWas] = useState(name);
  const latest = () => {
    setFind("");
    setShown(SHOWN);
    setPaused(undefined);
  };
  // The other view starts afresh, but the switch stays in the page, so it keeps the focus.
  if (was !== name) {
    setWas(name);
    latest();
  }
  const box = useRef<HTMLDivElement>(null);
  const source = paused ?? items;
  const needle = find.trim().toLowerCase();
  const lines = needle && words ? source.filter((e) => words(e).toLowerCase().includes(needle)) : source;
  const last = paused?.at(-1)?.id ?? -Infinity;
  const missed = paused ? items.filter((e) => e.id > last).length : 0;

  useLayoutEffect(() => {
    if (!paused && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [items, paused, name]);
  const pause = () => setPaused((p) => p ?? items);
  const onScroll = () => {
    const el = box.current!;
    if (el.scrollHeight - el.scrollTop - el.clientHeight > 24) pause();
    else if (paused && !words) latest();
  };
  return (
    <section className={`pane ${name}`} aria-label={tabs.view}>
      <div className="pane-head">
        <div className="switch">
          {tabs.views.map((v) => <button key={v} type="button" aria-pressed={tabs.view === v} onClick={() => tabs.onView(v)}>{v}</button>)}
        </div>
        {words && <label>Find <input type="search" value={find} onChange={(e) => { pause(); setFind(e.target.value); }} /></label>}
        {head}
      </div>
      <div className="pane-body" ref={box} onScroll={onScroll} onFocus={words && pause} tabIndex={0} role="region" aria-label={label}>
        {dropped && <p className="note">Older lines are no longer kept on this page.</p>}
        {lines.length > shown && <button type="button" className="plain" onClick={() => { pause(); setShown((n) => n + SHOWN); }}>Show {Math.min(SHOWN, lines.length - shown)} earlier lines</button>}
        {!lines.length ? <p className="empty">{needle ? "No line matches." : empty}</p> : <ol>{lines.slice(-shown).map(line)}</ol>}
      </div>
      {paused && <p className="paused">Paused. {plural(missed, "new line")}. <button type="button" className="plain" onClick={latest}>Go to latest</button></p>}
    </section>
  );
}
