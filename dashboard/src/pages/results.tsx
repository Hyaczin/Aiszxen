import { flushSync } from "react-dom";
import { api } from "../api";
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { Literal, Severity, Text } from "../components/marks";
import { Facts, Section } from "../components/page";
import { list, plural, sum, text, unchecked } from "../format";
import { CLEAR, MarkForm, type Mark } from "../manage/mark";
import { mayHaveChanged, Status, useSend } from "../manage/parts";
import { fadeIn } from "../motion";
import { Link, navigate, paths, useSearch } from "../router";
import { CONFIDENCES, SEVERITIES, type Finding, type MatrixRow, type Report } from "../types";
import { When } from "./engagement";

const FILTERS = ["severity", "confidence", "classification"] as const;
export type Filters = Record<(typeof FILTERS)[number], string[]> & { q: string };

/** Filters live in the URL, with the contract's own names and literals. */
export function readFilters(search: string): Filters {
  const p = new URLSearchParams(search);
  return { severity: p.getAll("severity"), confidence: p.getAll("confidence"), classification: p.getAll("classification"), q: p.get("q") ?? "" };
}

export function writeFilters(f: Filters): string {
  const p = new URLSearchParams();
  for (const k of FILTERS) for (const v of f[k]) p.append(k, v);
  if (f.q) p.set("q", f.q);
  const search = p.toString();
  return search && `?${search}`;
}

export const matches = (f: Filters) => {
  const needle = f.q.trim().toLowerCase();
  return (x: Finding) =>
    FILTERS.every((k) => !f[k].length || f[k].includes(x[k] ?? "")) &&
    (!needle || [x.id, x.rule_id, x.title, x.where, x.location, x.description].some((v) => v?.toLowerCase().includes(needle)));
};

const rank = (order: readonly string[], value: string | undefined) => {
  const i = order.indexOf(value ?? "");
  return i < 0 ? order.length : i;
};

/** Critical first, then levels this interface does not know. Inside a level: confidence high first, then the backend's order. */
export function bySeverity(findings: Finding[]): [string | undefined, Finding[]][] {
  const groups = new Map<string | undefined, Finding[]>();
  for (const f of findings) groups.set(f.severity, [...(groups.get(f.severity) ?? []), f]);
  return [...groups]
    .sort(([a], [b]) => rank(SEVERITIES, a) - rank(SEVERITIES, b))
    .map(([s, fs]) => [s, fs.sort((a, b) => rank(CONFIDENCES, a.confidence) - rank(CONFIDENCES, b.confidence))]);
}

/** A count only. Raw file names are never shown, even if one were sent. */
export function fileCount(f: Finding): string {
  const evidence = list(f.evidence);
  if (!evidence.length) return "No evidence attached";
  if (evidence.some((e) => typeof e.file_count !== "number")) return "Number of raw files not supplied";
  return plural(sum(evidence.map((e) => e.file_count)), "raw file");
}

const unplaced = (r: MatrixRow) => (r.total ?? 0) - sum(CONFIDENCES.map((c) => Number(r[c] ?? 0)));

function Matrix({ rows, filters, href }: { rows: MatrixRow[]; filters: Filters; href: (f: Filters) => string }) {
  const extra = rows.some((r) => unplaced(r) > 0);
  const only = (values: string[], value: string | null) => (value ? values.length === 1 && values[0] === value : values.length === 0);
  const cell = (severity: string, confidence: string | null, n: unknown) => {
    if (typeof n !== "number") return <span className="sr-only">not supplied</span>;
    const active = only(filters.severity, severity) && only(filters.confidence, confidence);
    return (
      <Link href={href({ ...filters, severity: [severity], confidence: confidence ? [confidence] : [] })} aria-current={active ? "true" : undefined}
        aria-label={`${n}: severity ${severity}, ${confidence ? `confidence ${confidence}` : "any confidence"}`}>{n}</Link>
    );
  };
  return (
    <table className="matrix">
      <caption>Open results by severity and confidence. Each number filters the list. The numbers always count all open results, whatever filter is active.</caption>
      <thead>
        <tr><td /><th scope="colgroup" colSpan={CONFIDENCES.length + (extra ? 1 : 0)}>Confidence</th><td /></tr>
        <tr>
          <th scope="col">Severity</th>
          {CONFIDENCES.map((c) => <th key={c} scope="col">{c}</th>)}
          {extra && <th scope="col">Other</th>}
          <th scope="col">Total</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.severity}>
            <th scope="row"><Severity value={r.severity} /></th>
            {CONFIDENCES.map((c) => <td key={c}>{cell(r.severity, c, r[c])}</td>)}
            {extra && <td>{unplaced(r)}</td>}
            <td>{cell(r.severity, null, r.total)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function FindingDetail({ finding: f, evidenceHref }: { finding: Finding; evidenceHref: string }) {
  const steps = list(f.next_steps);
  const items: [string, ReactNode][] = [
    ["Description", f.description && <Text value={f.description} />],
    ["Impact", f.impact && <Text value={f.impact} />],
    ["Recommendation", f.recommendation && <Text value={f.recommendation} />],
    ["Next steps", steps.length ? <ul className="lines">{steps.map((s, i) => <li key={i}><Text value={s} /></li>)}</ul> : "None recorded"],
    ["Location", f.location && <Literal value={f.location} />],
  ];
  for (const [k, v] of Object.entries(f.details ?? {})) items.push([`Detail: ${k}`, <Literal value={v} />]);
  if (f.analyst_classification) items.push(["Classified by an analyst as", <Literal value={f.analyst_classification} />]);
  if (f.analyst_notes) items.push(["Analyst's notes", <Text value={f.analyst_notes} />]);
  items.push(
    ["First seen", f.first_seen_at && <When at={f.first_seen_at} />],
    ["Last seen", f.last_seen_at && <When at={f.last_seen_at} />],
    ["Result and rule", <><Literal value={f.id} />{f.rule_id && <>, <Literal value={f.rule_id} /></>}</>],
    ["Evidence", <>{fileCount(f)}. {list(f.evidence).length > 0 && <>Raw files are not shown. <Link href={evidenceHref}>Go to Evidence</Link></>}</>],
  );
  return <><Facts items={items} /><p className="note">Masked by the redactor.</p></>;
}

function FindingItem({ finding: f, evidenceHref, wanted, outcome, mark }: { finding: Finding; evidenceHref: string; wanted: boolean; outcome: ReactNode; mark: ReactNode }) {
  // With an outcome, this is the result that was just classified. It may have moved here from another list.
  const [open, setOpen] = useState(wanted || !!outcome);
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const detail = useRef<HTMLDivElement>(null);

  // Reached through a link to this one result: open it and go there.
  useEffect(() => {
    // After a classification the focus belongs to its outcome.
    if (!wanted || outcome) return;
    setOpen(true);
    button.current?.scrollIntoView?.({ block: "center" });
    button.current?.focus({ preventScroll: true });
  }, [wanted]);
  useEffect(() => {
    if (open) fadeIn(detail.current);
  }, [open]);

  return (
    <li className="finding">
      <h4>
        <button ref={button} type="button" className="disclose" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d={open ? "M1 3h8L5 8Z" : "M3 1v8l5-4Z"} fill="currentColor" /></svg>
          <Text value={f.title || f.id} />
        </button>
      </h4>
      <p className="finding-meta">
        {f.where || f.location ? <Literal value={f.where || f.location} /> : <span>Place not supplied</span>}
        <span>Confidence {f.confidence ? <Text value={f.confidence} /> : "not supplied"}</span>
        {f.classification ? <Literal value={f.classification} /> : <span>Classification not supplied</span>}
        {f.status && f.status !== "open" && <span>Status <Literal value={f.status} /></span>}
        <span>{fileCount(f)}</span>
      </p>
      <div id={id} ref={detail} hidden={!open}>{open && <><FindingDetail finding={f} evidenceHref={evidenceHref} /><h5>Classify</h5>{mark}</>}{outcome}</div>
    </li>
  );
}

export function Results({ report, slug, target, onChanged }: { report: Report; slug: string; target: string; onChanged: () => void }) {
  const search = useSearch();
  const sender = useSend();
  /** The result that was classified last. What happened is said there, wherever it is now. */
  const [marked, setMarked] = useState<string>();
  useEffect(() => {
    // It moved to another list, and the place that had the focus is gone.
    if (marked && document.activeElement === document.body) sender.status.current?.focus();
  }, [report, marked, sender.status]);
  const filters = useMemo(() => readFilters(search), [search]);
  const wanted = new URLSearchParams(search).get("finding");
  const href = (f: Filters) => paths.results(slug, target, writeFilters(f));

  const findings = report.findings;
  const all = list(findings?.groups).flatMap((g) => list(g.entries));
  const shown = all.filter(matches(filters));
  const falsePositives = list(findings?.false_positives);
  const notReproduced = list(findings?.not_reproduced);
  const known = [...all, ...falsePositives, ...notReproduced];
  const checked = report.target?.checked;
  const warning = report.summary?.stale_warning && <p className="notice"><Text value={report.summary.stale_warning} /></p>;

  if (checked === false && known.length === 0) {
    return <><p className="empty">{unchecked(report.scope?.state)}.</p>{warning}</>;
  }

  const matrix = report.scales?.matrix;
  const rows = list(matrix);
  const matrixTotal = sum(rows.map((r) => r.total));
  const kinds = list(report.scales?.classifications).filter((k) => k.classification && k.classification !== "false_positive");
  const toggleKind = (c: string): Filters => ({
    ...filters,
    classification: filters.classification.includes(c) ? filters.classification.filter((x) => x !== c) : [...filters.classification, c],
  });
  const filtered = search !== "" && writeFilters(filters) !== "";
  const showing = [
    filters.severity.length ? `severity ${filters.severity.join(" or ")}` : "any severity",
    filters.confidence.length ? `confidence ${filters.confidence.join(" or ")}` : "any confidence",
    ...(filters.classification.length ? [`classification ${filters.classification.join(" or ")}`] : []),
    ...(filters.q ? [`text “${filters.q}”`] : []),
  ].join(", ");
  const mark: Mark = async (f, classification, note) => {
    flushSync(() => setMarked(f.id));
    if (!classification) return sender.say("Choose a classification first."), false;
    const answer = await sender.send(api.mark(f.id), { classification, ...(note && { note }) }, {
      asking: "save the classification", not: "The classification was not changed.", subject: "result",
      done: (a) => `${classification === CLEAR ? "The analyst's classification was removed" : `Saved as ${classification}`}. It counts as ${text(a.effective_classification) || "not supplied"}.`,
    });
    if (mayHaveChanged(answer)) onChanged();
    return answer?.kind === "accepted";
  };
  const listed = [...shown, ...notReproduced, ...falsePositives].some((f) => f.id === marked);
  const items = (fs: Finding[]) => (
    <ul className="findings">
      {fs.map((f) => <FindingItem key={f.id} finding={f} evidenceHref={paths.evidence(slug, target)} wanted={f.id === wanted}
        outcome={f.id === marked && <Status sender={sender} />} mark={<MarkForm finding={f} meanings={report.scales?.classifications} onMark={mark} />} />)}
    </ul>
  );

  return (
    <>
      {warning}
      {marked && !listed && <div className="notice"><p>The result <Literal value={marked} /> is not in the lists below now. A filter may hide it.</p><Status sender={sender} /></div>}
      {report.scope?.state === "out_of_scope" && <p className="notice">This target is out of scope. Results already recorded for it can still be read here.</p>}
      {wanted && !known.some((f) => f.id === wanted) && <p className="notice">The result <Literal value={wanted} /> is not in this report.</p>}
      {checked === undefined && <p className="note">No coverage data. A zero here may not mean that something was checked.</p>}

      <Section id="matrix" title="Severity by confidence" supplied={!!matrix} empty={!rows.length && "The matrix is empty."}>
        <Matrix rows={rows} filters={filters} href={href} />
        {findings && matrixTotal !== all.length && (
          <p className="notice">The table counts {matrixTotal}, but the list below holds {all.length}. The backend's numbers do not agree.</p>
        )}
      </Section>

      <Section id="open" title={`Open results ${all.length}`} supplied={!!findings}>
        {kinds.length > 0 && all.length > 0 && (
          <>
            <h3 id="kinds">Filter by classification</h3>
            <ul className="kinds" aria-labelledby="kinds">
              {kinds.map((k) => (
                <li key={k.classification}>
                  <Link href={href(toggleKind(k.classification!))} aria-current={filters.classification.includes(k.classification!) ? "true" : undefined}>
                    <Literal value={k.classification} /> {k.count}
                  </Link>
                  {k.meaning && <span className="sub"><Text value={k.meaning} /></span>}
                </li>
              ))}
            </ul>
          </>
        )}
        {all.length > 0 ? (
          <>
            <div className="toolbar">
              <label>Find <input type="search" value={filters.q} onChange={(e) => navigate(href({ ...filters, q: e.target.value }), { replace: true })} /></label>
              <span className="note">Raw files are not searched.</span>
            </div>
            <p className="showing">
              <span role="status">{filtered ? `Showing ${showing}. ${all.length - shown.length} hidden by filters.` : `Showing all ${plural(all.length, "open result")}.`}</span>{" "}
              {filtered && <Link href={paths.results(slug, target)}>Clear filters</Link>}
            </p>
            {shown.length === 0 && <p className="empty">No results match.</p>}
          </>
        ) : (
          <p className="empty">No open results recorded. The <Link href={paths.target(slug, target)}>target page</Link> lists which checks were and were not run.</p>
        )}
        {!!findings?.hypotheses_hidden && <p className="note">{plural(findings.hypotheses_hidden, "hypothesis", "hypotheses")} left out by the report.</p>}
        {bySeverity(shown).map(([severity, fs]) => (
          <section key={severity ?? ""} className="severity-group">
            <h3><Severity value={severity} /> <span className="count">{fs.length}</span></h3>
            {items(fs)}
          </section>
        ))}
        {findings?.last_assessment?.at && <p className="note">Last assessed <When at={findings.last_assessment.at} />.</p>}
      </Section>

      {notReproduced.length > 0 && (
        <Section id="not-reproduced" title={`Not reproduced ${notReproduced.length}`}>
          <p className="note">Seen in an earlier run and not in the last assessment. Not counted above, and not affected by the filters.</p>
          <h3 className="sr-only">Results not reproduced</h3>
          {items(notReproduced)}
        </Section>
      )}
      {falsePositives.length > 0 && (
        <Section id="false-positives" title={`False positives ${falsePositives.length}`}>
          <p className="note">Not counted above, and not affected by the filters.</p>
          <h3 className="sr-only">Results marked as false positive</h3>
          {items(falsePositives)}
        </Section>
      )}
    </>
  );
}
