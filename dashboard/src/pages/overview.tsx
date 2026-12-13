import { useState } from "react";
import { api, useResource } from "../api";
import { Count, Literal, OtherSeverities, Severity, Text } from "../components/marks";
import { AsOf, Loaded, PageHead } from "../components/page";
import { Table, type Cell, type Column } from "../components/table";
import { list, plural, time } from "../format";
import { NewEngagement } from "../manage/engagement";
import { Link, paths } from "../router";
import { SEVERITIES, type EngagementRow, type Overview as Data, type SeverityCounts } from "../types";

export const severityColumns: Column[] = SEVERITIES.map((s) => ({ label: s, head: <Severity value={s} />, num: true }));

/** The five severity cells, or one cell that says nothing was checked. Never a row of zeros for "unknown". */
export function severityCells(counts: SeverityCounts | undefined, checked: boolean | undefined, words: string): Cell[] {
  const found = SEVERITIES.some((s) => (counts?.[s] ?? 0) > 0);
  if (checked === false && !found) return [{ span: SEVERITIES.length, label: "Open results", node: words }];
  return SEVERITIES.map((s) => <Count key={s} n={counts?.[s]} severity={s} checked={checked} />);
}

function checkedText(e: EngagementRow) {
  if (e.targets === 0) return "No targets";
  const total = e.targets === undefined ? "" : plural(e.targets, "target");
  if (e.checked_targets === undefined) return total ? `${total}. No coverage data.` : "No coverage data";
  return `${e.checked_targets} of ${total || "an unknown number of targets"}`;
}

const someChecked = (e: EngagementRow) =>
  e.last_activity === null ? false : e.checked_targets === undefined ? undefined : e.checked_targets > 0;

function Engagements({ data }: { data: Data }) {
  const [find, setFind] = useState("");
  const all = list(data.engagements).sort((a, b) => (b.last_activity ?? "").localeCompare(a.last_activity ?? ""));
  if (!all.length) return <p className="empty">No engagements found in the connected data.</p>;
  const needle = find.trim().toLowerCase();
  const shown = all.filter((e) => `${e.name ?? ""} ${e.slug}`.toLowerCase().includes(needle));
  const gaps = shown.some((e) => someChecked(e) === undefined);
  return (
    <>
      <div className="toolbar">
        <label>Find <input type="search" value={find} onChange={(e) => setFind(e.target.value)} /></label>
        <p role="status" className="note">{needle ? `${shown.length} of ${plural(all.length, "engagement")}. ` : ""}Order: last activity, newest first.</p>
      </div>
      {shown.length ? (
        <Table
          caption="Engagements with their open results by severity"
          columns={[{ label: "Name" }, ...severityColumns, { label: "Targets checked" }, { label: "Last activity" }]}
          rows={shown.map((e) => ({
            key: e.slug,
            cells: [
              <>
                <Link href={paths.engagement(e.slug)}><Text value={e.name || e.slug} /></Link>
                {e.name && <span className="sub"><Literal value={e.slug} /></span>}
                <OtherSeverities counts={e.open_findings_by_severity} />
              </>,
              ...severityCells(e.open_findings_by_severity, someChecked(e), e.last_activity === null ? "No runs yet" : "No completed runs"),
              checkedText(e),
              e.last_activity ? <time dateTime={e.last_activity}>{time(e.last_activity)}</time>
                : e.last_activity === null ? "No runs yet" : "Not supplied",
            ],
          }))}
        />
      ) : <p className="empty">No engagement matches.</p>}
      {gaps && <p className="note">Where there is no coverage data, an empty cell does not mean zero.</p>}
    </>
  );
}

export function Overview() {
  const resource = useResource<Data>(api.overview());
  return (
    <>
      <PageHead title="Engagements"><AsOf resource={resource} /></PageHead>
      <NewEngagement />
      <Loaded resource={resource} what="engagements" notFound="The engagement list was not found.">
        {(data) => <Engagements data={data} />}
      </Loaded>
    </>
  );
}
