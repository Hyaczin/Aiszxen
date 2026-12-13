import { Component, lazy, Suspense, useMemo, useRef, useState, type ReactNode } from "react";
import { Literal, Text } from "../components/marks";
import { Loading, PageHead } from "../components/page";
import { list, plural, time } from "../format";
import { Announcer } from "../live/announce";
import { Band, StopButton, useStop } from "../live/band";
import type { Decided } from "../live/bay";
import { Record } from "../live/console";
import { Hold } from "../live/hold";
import { readGraph } from "../live/nodes";
import { Outline } from "../live/outline";
import { Activity, type Action } from "../live/streams";
import { useTask } from "../live/use-task";
import { cross } from "../motion";
import { Link, paths } from "../router";

const GraphView = lazy(() => import("../live/graph"));

/** A graph that fails must never take Stop and the approvals with it. The outline holds the same facts. */
class GraphBoundary extends Component<{ instead: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.instead : this.props.children;
  }
}

/** Why nothing can be decided at this moment. The server checks all of this again. */
function whyBlocked(live: ReturnType<typeof useTask>, control: ReturnType<typeof useStop>): string | undefined {
  if (control.ended) return "This job has ended. Nothing can be decided.";
  if (control.stopping) return "The job is stopping. This can no longer be approved.";
  if (control.outstanding) return "Stop requested. Decisions are off.";
  if (live.connection !== "live") return "Not connected. Decisions are off.";
  if (live.task?.status !== "waiting_approval") return "The job is working. You can decide when it waits for you.";
  return undefined;
}

function Job({ slug, id }: { slug: string; id: string }) {
  const live = useTask(id);
  const control = useStop(id, live);
  const stopButton = useRef<HTMLButtonElement>(null);
  const activity = useRef<HTMLElement>(null);
  const [view, setView] = useState<"graph" | "outline">(() => (window.matchMedia?.("(min-width: 900px)").matches ? "graph" : "outline"));
  // Recorded by the server in answer to this window, until the list of decisions has it too.
  const [approved, setApproved] = useState<ReadonlyMap<string, Action>>(new Map());
  const { task, approvals } = live;

  const graph = useMemo(() => readGraph(live.graph), [live.graph]);
  const actions = useMemo(() => {
    const all = new Map<string, Action>();
    for (const i of graph.items) if (i.kind === "intent" && i.ref) all.set(i.ref, { name: i.label });
    for (const [k, a] of approved) all.set(k, a);
    for (const d of live.decisions) if (d.decision === "approved") all.set(d.intent_id, { name: d.type, target: d.target, approvedBy: d.decided_by || "someone not named" });
    return all;
  }, [graph, approved, live.decisions]);

  const onDecided = ({ decision, type, members }: Decided, from: HTMLElement | null) => {
    if (decision !== "approved") return;
    setApproved((s) => new Map([...s, ...members.map((m) => [m.intent_id, { name: type, target: m.target, approvedBy: "you" }] as const)]));
    cross(from, activity.current, members.length > 1 ? `${members.length} approved` : `Approved ${type ?? ""}`);
  };

  if (live.error?.notFound && !task) {
    return <PageHead title="Job not found" trail={[{ href: paths.jobs(slug), label: "Jobs" }]}><p role="alert">This job is not in the connected data.</p></PageHead>;
  }
  const waiting = list(approvals?.groups).reduce((n, g) => n + list(g.members).length, 0);
  const outline = (note?: string) => (
    <div className="pane-body" tabIndex={0} role="region" aria-label="Outline">
      {note && <p role="status" className="note">{note}</p>}
      <Outline items={graph.items} links={graph.links} loaded={!!live.graph} />
    </div>
  );
  return (
    <div className="live">
      <div className="live-head">
        <PageHead title={task?.goal || `Job ${id}`} trail={[{ href: paths.engagement(slug), label: slug }, { href: paths.jobs(slug), label: "Jobs" }]}>
          {task ? (
            <p className="note">
              {control.stopping ? "stopping" : task.status ? <Literal value={task.status} /> : "Status not supplied"}{task.target && <> on <Literal value={task.target} /></>}{task.mode && <>, mode <Literal value={task.mode} /></>}
              {live.at && <>. {live.connection === "live" ? (control.ended ? "As of" : "Live") : "Last update"} {time(live.at)}</>}
            </p>
          ) : live.error ? <p role="alert" className="alert">Could not load the job. {live.error.message} Trying again.</p> : <Loading what="the job" />}
        </PageHead>
        {task && <StopButton control={control} ref={stopButton} />}
      </div>
      {task && (
        <>
          <Band taskId={id} live={live} control={control} waiting={waiting} stopButton={stopButton} />
          <div className="live-body">
            <div className="record">
              <section className="pane map" aria-labelledby="map-title">
                <div className="pane-head">
                  <h2 id="map-title" className="sr-only">Items and actions</h2>
                  <div className="switch">
                    <button type="button" aria-pressed={view === "graph"} onClick={() => setView("graph")}>Graph</button>
                    <button type="button" aria-pressed={view === "outline"} onClick={() => setView("outline")}>Outline</button>
                  </div>
                  <span className="note">{plural(graph.items.filter((i) => i.kind === "asset").length, "item")}, {plural(graph.items.filter((i) => i.kind === "intent").length, "action")}{graph.unread > 0 && `, ${graph.unread} could not be read`}{live.behind && ". Could not be updated. Trying again."}</span>
                </div>
                {view === "graph" && graph.items.length > 0
                  ? <GraphBoundary instead={outline("The graph could not be shown. This list has the same information.")}><Suspense fallback={outline("Graph is loading.")}><GraphView items={graph.items} links={graph.links} /></Suspense></GraphBoundary>
                  : outline()}
              </section>
              <Activity events={live.events} actions={actions} ended={control.ended} ref={activity} />
              <Record id={id} events={live.events} dropped={live.dropped} ended={control.ended} newest={Number(task.last_event_id ?? 0)} />
            </div>
            <Hold taskId={id} live={live} blocked={whyBlocked(live, control)} onDecided={onDecided} />
          </div>
          <details className="job-details">
            <summary>Job details</summary>
            <dl className="facts">
              {([["Job", task.task_id], ["Objective", task.objective], ["Stop reason", task.stop_reason], ["Counts", task.stats]] as const).map(([label, value]) => (
                <div key={label}><dt>{label}</dt><dd>{value === undefined || value === null || value === "" ? "Not supplied" : typeof value === "object" ? <div className="exact"><Text mono value={JSON.stringify(value, null, 2)} /></div> : <Text value={value} />}</dd></div>
              ))}
            </dl>
            <h3>Plan</h3>
            {list(task.plan?.subgoals).length ? (
              <ol className="lines">
                {list(task.plan?.subgoals).map((g, i) => (
                  <li key={g.id ?? i}><Text value={g.label} />: {g.status ? <Literal value={g.status} /> : "state not supplied"}{g.rationale && <span className="sub"><Text value={g.rationale} /></span>}</li>
                ))}
              </ol>
            ) : <p className="empty">No plan supplied.</p>}
            {control.ended && task.target && <p><Link href={paths.results(slug, task.target)}>Results for this target</Link></p>}
          </details>
        </>
      )}
    </div>
  );
}

export default function JobPage(props: { slug: string; id: string }) {
  return <Announcer><Job {...props} /></Announcer>;
}
