import { useCallback, useEffect, useRef, useState } from "react";
import { api, getJson, type LoadError } from "../api";
import { list } from "../format";
import { missedUntilLate } from "../styles/tokens";
import { hasEnded, type Approvals, type Decision, type Graph, type Task, type TaskEvent } from "./types";

// The backend is polled (contract: no SSE). One round asks for the state, then for what goes with it.
const POLL_MS = 2000;
const ANSWER_MS = 5000;
const KEPT_EVENTS = 5000;
const PAGE = 500;

export type Connection = "live" | "late" | "down";
export interface Live {
  task?: Task;
  approvals?: Approvals;
  events: TaskEvent[];
  dropped: boolean;
  graph?: Graph;
  decisions: Decision[];
  /** The graph or the list of decisions could not be updated. Deciding and Stop do not depend on them. */
  behind: boolean;
  connection: Connection;
  /** When the last complete round arrived. */
  at?: Date;
  /** When that round was started. A round answers a question only if it started after it. */
  asked: number;
  error?: LoadError;
  poll: () => void;
}

type State = Omit<Live, "poll" | "connection"> & { missed: number };

export function useTask(id: string): Live {
  const [state, setState] = useState<State>({ events: [], decisions: [], behind: false, dropped: false, asked: 0, missed: 0 });
  const wake = useRef<() => void>(() => {});

  useEffect(() => {
    const leave = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let running = false;
    let again = false;
    let cursor: number | string = 0;
    let graphOf = "";
    let wantGraph = true;
    let wantDecisions = true;
    const get = <T,>(url: string) => getJson<T>(url, AbortSignal.any([leave.signal, AbortSignal.timeout(ANSWER_MS)]));

    async function round() {
      clearTimeout(timer);
      if (running) {
        again = true;
        return;
      }
      running = true;
      const asked = performance.now();
      let wait = POLL_MS;
      let over = false;
      let known = false;
      try {
        const task = await get<Task>(api.task(id));
        known = true;
        const [approvals, page] = await Promise.all([
          get<Approvals>(api.approvals(id)),
          get<{ events?: TaskEvent[]; cursor?: number | string }>(api.events(id, cursor)),
        ]);
        const fresh = list(page.events);
        // Nodes can change without their number changing, and every change comes with an event.
        const graphKey = JSON.stringify(task.graph_counts ?? null);
        wantDecisions ||= fresh.some((e) => e.event?.startsWith("approval."));
        wantGraph ||= graphKey !== graphOf || fresh.length > 0;
        const side = <T,>(url: string) => get<T>(url).catch(() => undefined);
        const [graph, decided] = await Promise.all([
          wantGraph ? side<Graph>(api.graph(id)) : undefined, wantDecisions ? side<{ decisions?: Decision[] }>(api.decisions(id)) : undefined,
        ]);
        if (graph) wantGraph = false;
        if (decided) wantDecisions = false;
        const decisions = decided && list(decided.decisions);
        graphOf = graphKey;
        cursor = page.cursor ?? fresh.at(-1)?.id ?? cursor;
        const more = fresh.length >= PAGE;
        if (more) wait = 0;
        over = hasEnded(task) && !more && !wantGraph && !wantDecisions;
        if (leave.signal.aborted) return;
        setState((s) => {
          const last = s.events.at(-1)?.id ?? -Infinity;
          const events = fresh.length ? [...s.events, ...fresh.filter((e) => e.id > last)] : s.events;
          const kept = events.length > KEPT_EVENTS ? events.slice(-KEPT_EVENTS) : events;
          return { task, approvals, events: kept, dropped: s.dropped || kept !== events, graph: graph ?? s.graph, decisions: decisions ?? s.decisions, at: new Date(), asked, missed: 0, behind: wantGraph || wantDecisions };
        });
      } catch (e) {
        if (leave.signal.aborted) return;
        const error = e as LoadError;
        // A job the server does not know will not appear by asking again.
        over = !known && !!error.notFound;
        setState((s) => ({ ...s, missed: s.missed + 1, error }));
      } finally {
        running = false;
      }
      if (over && !again) return;
      timer = setTimeout(round, again ? 0 : wait);
      again = false;
    }

    wake.current = () => void round();
    const seen = () => document.visibilityState === "visible" && void round();
    document.addEventListener("visibilitychange", seen);
    setState({ events: [], decisions: [], behind: false, dropped: false, asked: 0, missed: 0 });
    void round();
    return () => {
      leave.abort();
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", seen);
    };
  }, [id]);

  const poll = useCallback(() => wake.current(), []);
  const { missed, ...rest } = state;
  const connection = missed >= missedUntilLate * 2 ? "down" : missed >= missedUntilLate ? "late" : "live";
  return { ...rest, connection, poll };
}
