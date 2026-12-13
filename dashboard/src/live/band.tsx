import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { api, post } from "../api";
import { Literal, Text } from "../components/marks";
import { plural, time } from "../format";
import { stopSettleMs } from "../styles/tokens";
import { useAnnounce } from "./announce";
import { Press } from "./press";
import { automaticRisks, hasEnded, isStopping } from "./types";
import type { Live } from "./use-task";

type Stop = { kind: "idle" | "confirming" | "sending" | "accepted" | "missing" } | { kind: "refused"; detail: string } | { kind: "unknown" | "finished"; since: number };

/** Asking for a stop. "Stopped" is never said here: that is the server's word (contract B). */
export function useStop(taskId: string, live: Live) {
  const announce = useAnnounce();
  const [stop, setStop] = useState<Stop>({ kind: "idle" });
  const { task, asked } = live;
  const stopping = isStopping(task);
  const ended = hasEnded(task);

  async function confirm() {
    const answer = await post(api.stop(taskId), {});
    if (answer.kind === "accepted") setStop({ kind: "accepted" });
    else if (answer.kind === "unknown") {
      setStop({ kind: "unknown", since: performance.now() });
      announce("We do not know if the stop arrived.", true);
    } else if (answer.status === 409) setStop({ kind: "finished", since: performance.now() });
    else {
      setStop({ kind: "refused", detail: answer.detail });
      announce("The server refused to stop this job.");
    }
    live.poll();
  }

  // Without an answer, the next round that starts later tells whether the server has the stop.
  if (stop.kind === "unknown" && asked > stop.since) setStop({ kind: stopping || ended ? "accepted" : "missing" });
  // A 409 means "already over" (contract). If the server still lists the job as going, there is no stop.
  if (stop.kind === "finished" && asked > stop.since && !ended) setStop({ kind: stopping ? "accepted" : "missing" });
  const missing = stop.kind === "missing";
  useEffect(() => {
    if (missing) announce("The server has no stop on record. The job may still be running.", true);
  }, [missing, announce]);
  const was = useRef<string>(undefined);
  useEffect(() => {
    const now = ended ? task?.status : stopping ? "stopping" : "going";
    if (was.current && was.current !== now) {
      if (now === "stopping") announce("Stopping. Requests can no longer be approved.");
      else if (now === "stopped") announce("Job stopped.");
      else if (ended) announce(`Job ended: ${task?.status}.`);
    }
    was.current = now;
  }, [ended, stopping, task?.status, announce]);

  return { stop, setStop, confirm, stopping, ended, outstanding: stop.kind === "sending" || stop.kind === "unknown" || (stop.kind === "finished" && !ended) || (stop.kind === "accepted" && !stopping && !ended) };
}
export type StopControl = ReturnType<typeof useStop>;

export function StopButton({ control, ref }: { control: StopControl; ref: React.Ref<HTMLButtonElement> }) {
  const { stop, setStop, stopping, ended } = control;
  if (ended || stopping) return null;
  const busy = stop.kind === "confirming" || control.outstanding;
  return <button ref={ref} type="button" aria-disabled={busy} onClick={() => !busy && setStop({ kind: "confirming" })}>Stop job</button>;
}

/** One reserved row: connection, stop and stage on the left, what waits on the right. Its size never changes. */
export function Band({ taskId, live, control, waiting, stopButton }: { taskId: string; live: Live; control: StopControl; waiting: number; stopButton: React.RefObject<HTMLButtonElement | null> }) {
  const { stop, setStop, confirm, stopping, ended } = control;
  const { task, connection, at } = live;
  const announce = useAnnounce();
  const question = useRef<HTMLParagraphElement>(null);
  const line = useRef<HTMLParagraphElement>(null);
  const asking = stop.kind === "confirming" && !stopping && !ended;
  const [resuming, setResuming] = useState<string>();
  const [long, setLong] = useState(false);

  useEffect(() => {
    if (asking) question.current?.focus();
  }, [asking]);
  useEffect(() => {
    if (!stopping) return setLong(false);
    const timer = setTimeout(() => setLong(true), 60_000);
    return () => clearTimeout(timer);
  }, [stopping]);
  useEffect(() => {
    if (connection === "down") announce("Connection lost.", true);
  }, [connection, announce]);

  const keep = () => {
    flushSync(() => setStop({ kind: "idle" }));
    stopButton.current?.focus();
  };
  const send = () => {
    flushSync(() => setStop({ kind: "sending" }));
    line.current?.focus();
    announce("Stop requested.");
    void confirm();
  };
  const resume = async () => {
    flushSync(() => setResuming("Asking the server to resume this job."));
    line.current?.focus();
    const answer = await post(api.resume(taskId), {});
    const words = answer.kind === "accepted" ? undefined : answer.kind === "refused" ? `Refused: ${answer.detail}. The job was not resumed.` : "Not confirmed. We do not know if the job was resumed.";
    setResuming(words);
    if (words) announce(words);
    live.poll();
  };

  const automatic = automaticRisks(task);
  const since = at ? time(at) : "the start";
  const requested = control.outstanding || stopping;
  // Parked with nothing to decide, as after the last denial: the server needs a word to go on.
  const parked = (task?.status === "waiting_approval" || task?.status === "created") && !requested && waiting === 0 && connection === "live";
  const running = task?.running_intents;
  const stillRunning = running ? ` ${plural(running, "action")} still running.` : "";
  const stopAt = live.events.findLast((e) => e.event === "task.stop_requested")?.ts;
  let words: React.ReactNode;
  if (connection === "down") words = <>Not connected since {since}. {requested ? "We do not know if the stop arrived." : ended ? "" : "The job may still be running."}</>;
  else if (connection === "late") words = <>Last update {since}. Checking.</>;
  else if (ended) {
    words = <>{stop.kind === "finished" && task?.status !== "stopped" && "The job finished before it could be stopped. "}{task?.status === "stopped" ? "Stopped" : <>Ended: <Literal value={task?.status} /></>}{task?.ended_at && ` at ${time(task.ended_at)}`}.</>;
  } else if (stopping) words = `${long ? "Still stopping" : "Stopping"}${stopAt ? ` since ${time(stopAt)}` : ""}.${stillRunning || " Waiting for the server to confirm the end."}`;
  else if (stop.kind === "sending") words = "Sending stop.";
  else if (stop.kind === "accepted") words = "Stop requested. Waiting for the server.";
  else if (stop.kind === "unknown") words = "We do not know if the stop arrived. Checking.";
  else if (stop.kind === "missing") words = "The server has no stop on record. The job may still be running.";
  else if (stop.kind === "refused") words = <>The server refused to stop this job: <Text value={stop.detail} /></>;
  else if (stop.kind === "finished") words = "The server refused the stop because it lists the job as over. Checking.";
  else if (resuming) words = resuming;
  else if (parked) words = "This job is not running, and nothing is waiting for you.";
  else words = task ? <>Phase: {task.phase ? <Literal value={task.phase} /> : "not supplied"}{running !== undefined && `. ${plural(running, "action")} running`}</> : "";

  return (
    <section className={connection === "live" ? "band" : "band band-cut"} aria-label="Job status"
      onKeyDown={(e) => e.key === "Escape" && asking && keep()}>
      <div className="band-left">
        {asking ? (
          <>
            <p ref={question} tabIndex={-1}><strong>Stop this job?</strong> Running actions may need time to end.</p>
            <div className="choices">
              <button type="button" onClick={keep}>Keep running</button>
              <Press word="Confirm stop" settleMs={stopSettleMs} onPress={send}>Confirm stop</Press>
            </div>
          </>
        ) : (
          <>
            <p ref={line} tabIndex={-1}>{words}</p>
            {(stop.kind === "missing" || stop.kind === "refused") && !ended && !stopping && <button type="button" onClick={() => setStop({ kind: "confirming" })}>Try again</button>}
            {parked && !resuming && <button type="button" onClick={() => void resume()}>Resume job</button>}
          </>
        )}
      </div>
      <p className="band-right">
        {waiting > 0 && <><span className="waiting-mark" aria-hidden="true" /> <a href="#hold">{plural(waiting, "request")} waiting</a><br /></>}
        <span className="note">{!automatic ? "Automatic: not known. Steps may run without asking." : automatic.length ? <>Automatic: <Literal value={automatic.join(", ")} /></> : "Automatic: off"}</span>
      </p>
    </section>
  );
}
