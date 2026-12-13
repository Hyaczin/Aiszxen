import { memo, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Literal, Text } from "../components/marks";
import { plural, text } from "../format";
import type { TaskEvent } from "./types";

/** What is known about one action: from its decision, its request, or its node in the graph. */
export interface Action {
  name?: string;
  target?: string;
  approvedBy?: string;
}
const clock = (ts: string | undefined) => (ts && !Number.isNaN(Date.parse(ts)) ? new Date(ts).toISOString().slice(11, 19) : text(ts));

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

const Line = memo(function Line({ e }: { e: TaskEvent }) {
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
/** Follows its end until someone scrolls, focuses or searches. Then nothing in it moves until they ask for the latest. */
export function Log({ events, dropped }: { events: TaskEvent[]; dropped: boolean }) {
  const [find, setFind] = useState("");
  const [shown, setShown] = useState(SHOWN);
  const [paused, setPaused] = useState<TaskEvent[]>();
  const box = useRef<HTMLDivElement>(null);
  const source = paused ?? events;
  const needle = find.trim().toLowerCase();
  const lines = needle ? source.filter((e) => `${e.event} ${e.message ?? ""} ${e.level}`.toLowerCase().includes(needle)) : source;
  const last = paused?.at(-1)?.id ?? -Infinity;
  const missed = paused ? events.filter((e) => e.id > last).length : 0;

  useLayoutEffect(() => {
    if (!paused && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [events, paused]);
  const pause = () => setPaused((p) => p ?? events);
  const onScroll = () => {
    const el = box.current!;
    if (el.scrollHeight - el.scrollTop - el.clientHeight > 24) pause();
  };
  return (
    <section className="pane log" aria-labelledby="log-title">
      <div className="pane-head">
        <h2 id="log-title">Log</h2>
        <label>Find <input type="search" value={find} onChange={(e) => { pause(); setFind(e.target.value); }} /></label>
      </div>
      <div className="pane-body" ref={box} onScroll={onScroll} onFocus={pause} tabIndex={0} role="region" aria-label="Log lines">
        {dropped && <p className="note">Older lines are no longer kept on this page.</p>}
        {lines.length > shown && <button type="button" className="plain" onClick={() => setShown((n) => n + SHOWN)}>Show {Math.min(SHOWN, lines.length - shown)} earlier lines</button>}
        {!lines.length ? <p className="empty">{needle ? "No line matches." : "No lines yet."}</p> : <ol>{lines.slice(-shown).map((e) => <Line key={e.id} e={e} />)}</ol>}
      </div>
      {paused && (
        <p className="paused">Paused. {plural(missed, "new line")}. <button type="button" className="plain" onClick={() => { setFind(""); setShown(SHOWN); setPaused(undefined); }}>Go to latest</button></p>
      )}
    </section>
  );
}
