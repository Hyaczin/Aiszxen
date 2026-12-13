import { useState, type ReactNode } from "react";
import { api, useResource } from "../api";
import { Literal, RunStatus, Text } from "../components/marks";
import { AsOf, Facts, Loaded, PageHead, Section } from "../components/page";
import { Table, type Column } from "../components/table";
import { elapsed, list, plural, text } from "../format";
import { Form } from "../manage/parts";
import { Link, navigate, paths } from "../router";
import type { HistoryRun, RunDetail, RunHistory } from "../types";
import { When } from "./engagement";

const columns = (...labels: string[]): Column[] => labels.map((label) => ({ label }));
const trail = (slug: string, target: string, more: { href: string; label: string }[] = []) =>
  [{ href: paths.overview(), label: "Engagements" }, { href: paths.engagement(slug), label: slug }, { href: paths.target(slug, target), label: target }, ...more];
const ended = (r: { ended_at?: string | null; status?: string }) => (r.ended_at ? <When at={r.ended_at} /> : r.status === "running" ? "Not ended" : "Not supplied");
const took = (seconds: number | null | undefined) => (typeof seconds === "number" ? elapsed(seconds) : "Not supplied");

/** A scan counts checks by state, a report counts files. The names are shown as received. */
function Counts({ counts }: { counts: Record<string, number> | null | undefined }) {
  const names = Object.entries(counts ?? {});
  return <>{names.length ? names.map(([name, n]) => <span key={name} className="line"><Literal value={name} /> {text(n)}</span>) : counts ? "None" : "Not supplied"}</>;
}

/** Two runs, the older first. The server's own choice of the latest runs is a separate link. */
function Choose({ runs, slug, target }: { runs: HistoryRun[]; slug: string; target: string }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [line, setLine] = useState("");
  const choose = (label: string, value: string, set: (v: string) => void) => (
    <label className="field"><span>{label}</span>
      <select value={value} onChange={(e) => { set(e.target.value); setLine(""); }}>
        <option value="">Choose</option>
        {runs.map((r) => <option key={r.run_id} value={r.run_id}>{[r.run_id, r.command, r.started_at?.slice(0, 10)].filter(Boolean).join(", ")}</option>)}
      </select>
    </label>
  );
  const compare = () => {
    if (!from || !to) return setLine("Choose two runs first.");
    if (from === to) return setLine("Choose two different runs.");
    navigate(paths.compare(slug, target, from, to));
  };
  return (
    <>
      <p><Link href={paths.compare(slug, target)}>Compare the latest runs</Link></p>
      <Form label="Compare two runs" onSend={compare}>
        {choose("Earlier run", from, setFrom)}
        {choose("Later run", to, setTo)}
        <button>Compare</button>
        <p role="status">{line}</p>
      </Form>
    </>
  );
}

export function Runs({ slug, target }: { slug: string; target: string }) {
  const resource = useResource<RunHistory>(api.history(slug, target));
  return (
    <>
      <PageHead title="Runs" trail={trail(slug, target)}><AsOf resource={resource} /></PageHead>
      <Loaded resource={resource} what="the runs" notFound="This target is not in the engagement.">
        {(data) => {
          const runs = list(data.runs);
          if (!data.runs) return <p className="empty">Not supplied by the backend.</p>;
          if (!runs.length) return <p className="empty">No runs yet.</p>;
          return (
            <>
              <Table caption="Runs against this target" columns={columns("Run", "Command", "Status", "Started", "Took", "Counts", "Raw files")}
                rows={runs.map((r, i) => ({
                  key: r.run_id ?? String(i),
                  cells: [
                    r.run_id ? <Link href={paths.run(slug, target, r.run_id)}><Literal value={r.run_id} /></Link> : "No id",
                    <><Literal value={r.command} />{r.profile && <span className="sub">Profile <Literal value={r.profile} /></span>}</>,
                    <RunStatus value={r.status} />, <When at={r.started_at} />, took(r.duration_s), <Counts counts={r.summary} />, text(r.evidence_count) || "Not supplied",
                  ],
                }))} />
              <Section id="compare" title="Compare" empty={runs.length < 2 && "There is only one run, so there is nothing to compare yet."}>
                <Choose runs={runs.filter((r) => r.run_id)} slug={slug} target={target} />
              </Section>
            </>
          );
        }}
      </Loaded>
    </>
  );
}

const names = (value: unknown): ReactNode => (Array.isArray(value) ? (value.length ? value.map((m, i) => <span key={i} className="line"><Literal value={m} /></span>) : "None") : value ? <Literal value={value} /> : undefined);

export function Run({ slug, target, run }: { slug: string; target: string; run: string }) {
  const resource = useResource<RunDetail>(api.run(slug, target, run));
  return (
    <>
      <PageHead title={run} mono trail={trail(slug, target, [{ href: paths.runs(slug, target), label: "Runs" }])}><AsOf resource={resource} /></PageHead>
      <Loaded resource={resource} what="the run" notFound="This run is not known for this target.">
        {({ run: r, units }) => (
          <>
            <Section id="about" title="About this run" supplied={!!r}>
              {r && (
                <Facts items={[
                  ["Command", r.command && <Literal value={r.command} />],
                  ["Profile", r.profile === null ? "None" : r.profile && <Literal value={r.profile} />],
                  ["Status", <RunStatus value={r.status} />],
                  ["Started", r.started_at && <When at={r.started_at} />],
                  ["Ended", ended(r)],
                  ["Took", took(r.duration_s)],
                  ["Highest level of action allowed", r.safety_ceiling && <Literal value={r.safety_ceiling} />],
                  ["Address used", r.pinned_address && <Literal value={r.pinned_address} />],
                  ["Modules", names(r.modules)],
                  ["Raw files", typeof r.evidence_count === "number" && <>{plural(r.evidence_count, "raw file")}, not shown here. <Link href={paths.evidence(slug, target)}>Go to Evidence</Link></>],
                ]} />
              )}
            </Section>
            <Section id="units" title="Checks in this run" supplied={!!units} empty={!list(units).length && "No checks recorded for this run."}>
              <p className="note">Masked by the redactor.</p>
              <Table caption="Checks in this run with their state" columns={columns("Check", "State", "Attempts", "Started", "Took", "Outcome")}
                rows={list(units).map((u, i) => ({
                  key: String(i),
                  cells: [
                    <Literal value={[u.module_id, u.unit_key].filter(Boolean).join(" / ")} />, u.state ? <Literal value={u.state} /> : "Not supplied", text(u.attempts) || "Not supplied",
                    u.started_at ? <When at={u.started_at} /> : "Not started", typeof u.duration_s === "number" ? elapsed(u.duration_s) : "None", u.detail ? <Text value={u.detail} /> : "None recorded",
                  ],
                }))} />
            </Section>
          </>
        )}
      </Loaded>
    </>
  );
}
