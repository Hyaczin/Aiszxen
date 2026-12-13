import { useEffect, useRef, useState } from "react";
import { api, getJson } from "../api";
import { Text } from "../components/marks";
import { list } from "../format";
import { clock, Follow, LogLine } from "./streams";
import type { TaskEvent } from "./types";

/** One line of the run (contract, `/console`). Two lines can carry the same id, so here each gets its own number. */
interface Line { id: number; ts?: string; stream?: string; text?: string }
const POLL_MS = 2000;
const ANSWER_MS = 5000;
const PAGE = 500;
const KEPT = 5000;
const START = { lines: [] as Line[], dropped: false, failed: false, loaded: false };

/**
 * Polls on its own, so a console that fails never holds up Stop or a decision. It ends when the job has ended
 * and a request made after that brought nothing new.
 */
function useConsole(id: string, open: boolean, ended: boolean, newest: number) {
  const [state, setState] = useState(START);
  const now = useRef({ ended, newest });
  now.current = { ended, newest };
  useEffect(() => {
    if (!open) return;
    const leave = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cursor = 0;
    let count = 0;
    async function round() {
      const final = now.current.ended;
      let wait = POLL_MS;
      let over = false;
      try {
        const page = await getJson<{ lines?: Line[]; cursor?: number }>(api.console(id, cursor), AbortSignal.any([leave.signal, AbortSignal.timeout(ANSWER_MS)]));
        if (leave.signal.aborted) return;
        const before = cursor;
        cursor = page.cursor ?? list(page.lines).at(-1)?.id ?? cursor;
        const fresh = list(page.lines).map((l) => ({ ...l, id: ++count }));
        const moved = cursor !== before;
        // Some events bring no line, so a short page is not the end. The event number says if there is more.
        if (moved && (fresh.length >= PAGE || cursor < now.current.newest)) wait = 0;
        over = final && !moved;
        setState((s) => {
          const all = fresh.length ? [...s.lines, ...fresh] : s.lines;
          const lines = all.length > KEPT ? all.slice(-KEPT) : all;
          return { lines, dropped: s.dropped || lines !== all, failed: false, loaded: true };
        });
      } catch {
        if (leave.signal.aborted) return;
        setState((s) => ({ ...s, failed: true }));
      }
      if (!over) timer = setTimeout(round, wait);
    }
    setState(START);
    void round();
    return () => {
      leave.abort();
      clearTimeout(timer);
    };
  }, [id, open]);
  return state;
}

const KINDS = ["system", "log", "cmd", "result"];
const VIEWS = ["Log", "Console"];

/**
 * The log, or what the run prints, in one place. The console is a view only: there is nowhere to type in it,
 * on purpose, because a command typed there would go past the approvals (BUILD-BRIEF-PHASE-2.md, B).
 */
export function Record({ id, events, dropped, ended, newest }: { id: string; events: TaskEvent[]; dropped: boolean; ended: boolean; newest: number }) {
  const [view, setView] = useState("Log");
  const out = useConsole(id, view === "Console", ended, newest);
  const tabs = { view, views: VIEWS, onView: setView };
  return view === "Log" ? (
    <Follow name="log" label="Log lines" items={events} dropped={dropped} tabs={tabs} empty="No lines yet."
      words={(e) => `${e.event} ${e.message ?? ""} ${e.level}`} line={(e) => <LogLine key={e.id} e={e} />} />
  ) : (
    <Follow name="console" label="Console lines" items={out.lines} dropped={out.dropped} tabs={tabs}
      empty={out.loaded ? "No lines yet." : out.failed ? "Not loaded." : "Loading."}
      head={out.failed && <span className="note" role="status">Could not be updated. Trying again.</span>}
      line={(l) => (
        <li key={l.id} className={`out-${KINDS.includes(l.stream ?? "") ? l.stream : "log"}`}><span className="clock">{clock(l.ts)}</span> <Text value={l.text} /></li>
      )} />
  );
}
