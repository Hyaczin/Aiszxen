import { api, useResource } from "../api";
import { Count, Literal, OtherSeverities, RunStatus, ScopeState, Severity } from "../components/marks";
import { AsOf, Loaded, PageHead, Section } from "../components/page";
import { Table } from "../components/table";
import { list, plural, sum, time, unchecked } from "../format";
import { EditEngagement } from "../manage/engagement";
import { Status, useSend } from "../manage/parts";
import { ScopeEditor } from "../manage/scope";
import { AddTarget, TargetActions } from "../manage/targets";
import { Link, paths } from "../router";
import { SEVERITIES, type EngagementDetail, type Run, type TargetRow } from "../types";
import { severityCells, severityColumns } from "./overview";

export const When = ({ at }: { at: string | null | undefined }) => (at ? <time dateTime={at}>{time(at)}</time> : <>Not supplied</>);

export function Runs({ runs, caption }: { runs: Run[]; caption: string }) {
  return (
    <>
      <Table
        caption={caption}
        columns={[{ label: "Run" }, { label: "Command" }, { label: "Profile" }, { label: "Status" }, { label: "Started" }, { label: "Ended" }]}
        rows={runs.map((r, i) => ({
          key: r.run_id ?? String(i),
          cells: [<Literal value={r.run_id ?? "No id"} />, <Literal value={r.command} />, <Literal value={r.profile} />, <RunStatus value={r.status} />,
            <When at={r.started_at} />, r.ended_at ? <When at={r.ended_at} /> : r.status === "running" ? "Not ended" : "Not supplied"],
        }))}
      />
      {runs.some((r) => r.status === "running") && (
        <p className="note">A run had not ended when this page was loaded. This page is not live and cannot stop it.</p>
      )}
    </>
  );
}

function ScopeTally({ targets }: { targets: TargetRow[] }) {
  // Grouped by exactly what the backend said, so the groups always add up to the total.
  const groups = new Map<string, { row: TargetRow; n: number }>();
  for (const t of targets) {
    const key = t.scope === "in_scope" ? `in_scope ${t.checked}` : (t.scope ?? "undecided");
    const group = groups.get(key);
    if (group) group.n++;
    else groups.set(key, { row: t, n: 1 });
  }
  return (
    <ul className="tally">
      {[...groups].map(([key, { row, n }]) => <li key={key}><ScopeState scope={row.scope} checked={row.checked} /><span className="count">{n}</span></li>)}
    </ul>
  );
}

function Totals({ targets }: { targets: TargetRow[] }) {
  const counted = targets.filter((t) => t.scope !== "out_of_scope");
  const outside = targets.filter((t) => t.scope === "out_of_scope");
  const total = (rows: TargetRow[], s: string) => sum(rows.map((t) => t.open_findings_by_severity?.[s]));
  const outsideTotal = sum(SEVERITIES.map((s) => total(outside, s)));
  const inScope = counted.filter((t) => t.scope === "in_scope");
  const checked = inScope.filter((t) => t.checked === true).length;
  const anyChecked = counted.some((t) => t.checked === true) ? true : counted.some((t) => t.checked === undefined) ? undefined : false;
  const found = SEVERITIES.some((s) => total(counted, s) > 0);
  return (
    <>
      {anyChecked === false && !found ? <p className="empty">{unchecked(inScope.length ? "in_scope" : undefined)}</p> : (
        <ul className="tally">
          {SEVERITIES.map((s) => <li key={s}><Severity value={s} /><Count n={total(counted, s)} severity={s} checked={anyChecked} /></li>)}
        </ul>
      )}
      <p className="note">
        {anyChecked === undefined ? "No coverage data. Empty cells do not mean zero."
          : `${plural(checked, "in-scope target")} checked, ${inScope.length - checked} not yet checked.`}{" "}
        Added up from the targets below.
      </p>
      {outsideTotal > 0 && <p className="note">{plural(outsideTotal, "result")} from targets now out of scope, not counted here.</p>}
    </>
  );
}

function Detail({ data, slug, onChanged }: { data: EngagementDetail; slug: string; onChanged: () => void }) {
  const sender = useSend();
  const targets = list(data.targets);
  const runs = list(data.recent_runs);
  const coverage = data.coverage_summary;
  return (
    <>
      {runs.length === 0 && targets.every((t) => !t.last_run && !t.checked) && data.recent_runs && (
        <p className="lead">No runs yet. Nothing has been checked.</p>
      )}
      <EditEngagement slug={slug} data={data} onChanged={onChanged} />
      <div className="grid gap-x-8 sm:grid-cols-3">
        <Section id="totals" title="Open results" supplied={!!data.targets} empty={!targets.length && "No targets, so no results."}><Totals targets={targets} /></Section>
        <Section id="scope" title={`Targets ${targets.length}`} supplied={!!data.targets} empty={!targets.length && "No targets in this engagement."}><ScopeTally targets={targets} /></Section>
        <Section id="checks" title="Checks" supplied={coverage?.total !== undefined} empty={coverage?.total === 0 && "No checks recorded."}>
          <p>{coverage?.open === undefined ? plural(coverage?.total ?? 0, "check") : `${coverage.open} of ${plural(coverage.total ?? 0, "check")} still open`}</p>
          <p className="note">Open means failed, incomplete, needing follow-up or out of date. Checks that were not run are not counted as open.</p>
        </Section>
      </div>
      <Section id="targets" title="Targets" supplied={!!data.targets}>
        <Status sender={sender} />
        {!targets.length ? <p className="empty">No targets in this engagement.</p> : <Table
          caption="Targets with scope and open results by severity"
          columns={[{ label: "Target" }, { label: "Scope" }, ...severityColumns, { label: "Last run" }, { label: "Actions" }]}
          rows={targets.map((t) => ({
            key: t.canonical,
            cells: [
              <>
                <Link href={paths.target(slug, t.canonical)}><Literal value={t.canonical} /></Link>
                <span className="sub"><Literal value={t.kind} />{t.status && t.status !== "active" && <>, <Literal value={t.status} /></>}</span>
                <OtherSeverities counts={t.open_findings_by_severity} />
              </>,
              <ScopeState scope={t.scope} checked={t.checked} />,
              ...severityCells(t.open_findings_by_severity, t.checked, unchecked(t.scope)),
              t.last_run ? <><RunStatus value={t.last_run.status} /><span className="sub">{t.last_run.ended_at ? <When at={t.last_run.ended_at} /> : "No end time"}</span></>
                : t.last_run === null ? "No runs yet" : "Not supplied",
              t.status === "archived" ? "Archived" : <TargetActions slug={slug} target={t.canonical} sender={sender} onChanged={onChanged} />,
            ],
          }))}
        />}
        <AddTarget slug={slug} onChanged={onChanged} />
      </Section>
      <Section id="rules" title="Scope rules"><ScopeEditor slug={slug} scope={data.scope} onChanged={onChanged} /></Section>
      <Section id="runs" title="Recent runs" supplied={!!data.recent_runs} empty={!runs.length && "No runs yet."}>
        <Runs runs={runs} caption="Recent runs of this engagement" />
      </Section>
    </>
  );
}

export function Engagement({ slug }: { slug: string }) {
  const resource = useResource<EngagementDetail>(api.engagement(slug));
  return (
    <>
      <PageHead title={resource.data?.name || slug} trail={[{ href: paths.overview(), label: "Engagements" }]}><AsOf resource={resource} /></PageHead>
      <Loaded resource={resource} what="the engagement" notFound="This engagement is not in the connected data.">
        {(data) => <Detail data={data} slug={slug} onChanged={resource.reload} />}
      </Loaded>
    </>
  );
}
