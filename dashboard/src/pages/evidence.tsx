import { api, useResource } from "../api";
import { Literal, Severity, Text } from "../components/marks";
import { Facts, Loaded, Section } from "../components/page";
import { Table } from "../components/table";
import { bytes, list, plural, sum } from "../format";
import { Link, paths } from "../router";
import type { EvidenceIndex, Report } from "../types";
import { fileCount } from "./results";

function Index({ index }: { index: EvidenceIndex }) {
  const fromReport = list(index.from_report);
  const raw = list(index.raw_files);
  return (
    <>
      <Section id="from-report" title="From the report" supplied={!!index.from_report}
        empty={!fromReport.length && "The report holds no evidence entries of its own."}>
        <p className="note">Masked by the redactor.</p>
        {fromReport.map((e, i) => (
          <article key={e.id ?? i} className="entry">
            <h3>{e.description ? <Text value={e.description} /> : "No description"}</h3>
            <Facts items={[
              ["Kind", e.kind && <Literal value={e.kind} />],
              ["Size", typeof e.size === "number" && bytes(e.size)],
              ["SHA-256", e.sha256 && <Literal value={e.sha256} />],
              ["Entry", e.id && <Literal value={e.id} />],
            ]} />
          </article>
        ))}
      </Section>
      <Section id="raw" title="Raw files" supplied={!!index.raw_files} empty={!raw.length && "No raw files recorded."}>
        <div className="raw">
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
            <path d="M2 8c2 3 5 4.5 8 4.5S16 11 18 8M4.5 11 3 13.5M15.5 11l1.5 2.5M10 12.5v3" />
          </svg>
          <div>
            <p><strong>{plural(sum(raw.map((r) => r.count)), "raw file")} not shown.</strong> Raw files are as collected. Secrets in them were not masked. They cannot be opened in this version.</p>
            <ul className="tally">
              {raw.map((r, i) => <li key={r.id ?? i}><Literal value={r.kind ?? "kind not supplied"} /><span className="count">{r.count ?? "not supplied"}</span></li>)}
            </ul>
          </div>
        </div>
      </Section>
    </>
  );
}

export function Evidence({ report, slug, target }: { report: Report; slug: string; target: string }) {
  const index = useResource<EvidenceIndex>(api.evidence(slug, target));
  const findings = list(report.findings?.groups).flatMap((g) => list(g.entries));
  return (
    <>
      <Loaded resource={index} what="the evidence list" notFound="The evidence list for this target was not found.">
        {(data) => <Index index={data} />}
      </Loaded>
      <Section id="by-result" title="Open results and their raw files" supplied={!!report.findings}
        empty={!findings.length && "No open results recorded."}>
        <Table caption="Open results with severity, confidence and number of raw files"
          columns={[{ label: "Result" }, { label: "Severity" }, { label: "Confidence" }, { label: "Raw files" }]}
          rows={findings.map((f) => ({
            key: f.id,
            cells: [
              <Link href={paths.results(slug, target, `?finding=${encodeURIComponent(f.id)}`)}><Text value={f.title || f.id} /></Link>,
              <Severity value={f.severity} />,
              f.confidence ? <Text value={f.confidence} /> : "Not supplied",
              fileCount(f),
            ],
          }))} />
      </Section>
    </>
  );
}
