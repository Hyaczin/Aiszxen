import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { api, post, useResource } from "../api";
import { Literal, ScopeState, Text } from "../components/marks";
import { AsOf, Loaded, PageHead, Section } from "../components/page";
import { Table } from "../components/table";
import { list } from "../format";
import { Announcer } from "../live/announce";
import { Press } from "../live/press";
import { automaticRisks, hasEnded, isStopping, type Task } from "../live/types";
import { Link, navigate, paths } from "../router";
import { approveSettleMs } from "../styles/tokens";
import type { EngagementDetail } from "../types";
import { When } from "./engagement";

const MODES = ["assisted", "semi_auto", "auto"];
/** These never run without a decision, whatever the setting (direction-01.md 8.11). A policy that says otherwise is not offered. */
const NEVER_ALONE = ["intrusive", "destructive"];
const tooWide = (risks: string[] | undefined) => !!risks?.some((r) => NEVER_ALONE.includes(r));
/** What a mode runs without asking, in the server's current policy. */
function aboutMode(risks: string[] | undefined) {
  if (!risks) return "What runs without asking is not known. Steps may run without asking.";
  if (tooWide(risks)) return <>Not offered. The server's policy would run <Literal value={risks.join(", ")} /> actions without asking, and intrusive and destructive actions must always need your decision.</>;
  if (!risks.length) return "Every action waits for your decision.";
  return <>Runs without asking: <Literal value={risks.join(", ")} />. Everything else waits for your decision.</>;
}
const OBJECTIVES = ["web", "full", "credentials", "ad", "custom"];

function Start({ slug, engagement }: { slug: string; engagement: EngagementDetail }) {
  const targets = list(engagement.targets).filter((t) => t.scope === "in_scope");
  const policy = useResource<Pick<Task, "approval_policy">>(api.policy()).data?.approval_policy;
  const risksOf = (m: string) => automaticRisks({ mode: m, approval_policy: policy });
  const about = (m: string) => aboutMode(risksOf(m));
  const [target, setTarget] = useState("");
  const [goal, setGoal] = useState("");
  const [objective, setObjective] = useState("web");
  const [mode, setMode] = useState<string>("assisted");
  const [asking, setAsking] = useState(false);
  const [line, setLine] = useState("");
  const sentence = useRef<HTMLParagraphElement>(null);
  const status = useRef<HTMLParagraphElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  if (!targets.length) return <p className="empty">No target of this engagement is in scope, so no job can be started. <Link href={paths.engagement(slug)}>Targets and scope of this engagement</Link></p>;

  const chosen = targets.find((t) => t.canonical === target);
  const change = <T,>(set: (value: T) => void) => (value: T) => {
    set(value);
    setAsking(false);
  };
  const review = () => {
    const missing = !target ? "Choose a target first." : !goal.trim() ? "Write a goal first." : tooWide(risksOf(mode)) ? "This mode is not offered with the server's policy. Choose another." : "";
    flushSync(() => {
      setLine(missing);
      setAsking(!missing);
    });
    (missing ? status : sentence).current?.focus();
  };
  const start = async () => {
    flushSync(() => {
      setAsking(false);
      setLine("Asking the server to start the job.");
    });
    status.current?.focus();
    const answer = await post(api.startTask(), { engagement: slug, target, goal: goal.trim(), objective, mode });
    if (answer.kind === "accepted" && answer.body.task_id) navigate(paths.job(slug, String(answer.body.task_id)));
    else if (answer.kind === "refused") setLine(`Refused: ${answer.detail}. No job was started.`);
    else setLine("Not confirmed. We do not know if the job was started. Choose “Load again” and look at the list before you try again.");
  };
  return (
    <div className="start">
      <label>Target
        <select value={target} onChange={(e) => change(setTarget)(e.target.value)}>
          <option value="">Choose</option>
          {targets.map((t) => <option key={t.canonical}>{t.canonical}</option>)}
        </select>
      </label>
      <label>Goal, in your words <input value={goal} onChange={(e) => change(setGoal)(e.target.value)} /></label>
      <label>Objective
        <select value={objective} onChange={(e) => change(setObjective)(e.target.value)}>{OBJECTIVES.map((o) => <option key={o}>{o}</option>)}</select>
      </label>
      <fieldset>
        <legend>Mode</legend>
        {MODES.map((name) => (
          <label key={name} className="mode">
            <input type="radio" name="mode" checked={mode === name} disabled={tooWide(risksOf(name))} onChange={() => change(setMode)(name)} />
            <span><Literal value={name} /><span className="sub">{about(name)}</span></span>
          </label>
        ))}
      </fieldset>
      <button type="button" ref={opener} onClick={review}>Continue to start</button>
      <p ref={status} tabIndex={-1} role="status"><Text value={line} /></p>
      {asking && (
        <div role="group" aria-labelledby="start-ask" className="confirm">
          <p id="start-ask" ref={sentence} tabIndex={-1}><strong>Start a job against <Literal value={target} /> in mode <Literal value={mode} />?</strong></p>
          <div>Scope of the target when this page was loaded: <ScopeState scope={chosen?.scope} checked={chosen?.checked} /></div>
          <p>{about(mode)}</p>
          <div className="choices">
            <button type="button" onClick={() => { flushSync(() => setAsking(false)); opener.current?.focus(); }}>Go back</button>
            <Press word="Start" settleMs={approveSettleMs} onPress={() => void start()}>Start job</Press>
          </div>
        </div>
      )}
    </div>
  );
}

export default function Jobs({ slug }: { slug: string }) {
  const jobs = useResource<{ tasks?: Task[] }>(api.tasks(slug));
  const engagement = useResource<EngagementDetail>(api.engagement(slug));
  return (
    <Announcer>
      <PageHead title="Jobs" trail={[{ href: paths.engagement(slug), label: engagement.data?.name || slug }]}><AsOf resource={jobs} /></PageHead>
      <Loaded resource={jobs} what="the jobs" notFound="This engagement is not in the connected data.">
        {(data) => {
          const tasks = list(data.tasks);
          return !tasks.length ? <p className="empty">No jobs yet.</p> : (
            <Table caption="Jobs of this engagement" columns={["Job", "Target", "Mode", "Status", "Started", "Ended"].map((label) => ({ label }))}
              rows={tasks.map((t) => ({
                key: t.task_id,
                cells: [
                  <><Link href={paths.job(slug, t.task_id)}>{t.goal ? <Text value={t.goal} /> : "No goal supplied"}</Link><span className="sub"><Literal value={t.task_id} /></span></>,
                  <Literal value={t.target} />, t.mode ? <Literal value={t.mode} /> : "Not supplied",
                  isStopping(t) ? "stopping" : t.status === "waiting_approval" ? <span className="state"><span className="waiting-mark" aria-hidden="true" /><Literal value={t.status} /></span> : <Literal value={t.status} />,
                  <When at={t.started_at} />, t.ended_at ? <When at={t.ended_at} /> : hasEnded(t) ? "Not supplied" : "Not ended",
                ],
              }))} />
          );
        }}
      </Loaded>
      <Section id="start" title="Start a job">
        <Loaded resource={engagement} what="the targets" notFound="This engagement is not in the connected data.">{(data) => <Start slug={slug} engagement={data} />}</Loaded>
      </Section>
    </Announcer>
  );
}
