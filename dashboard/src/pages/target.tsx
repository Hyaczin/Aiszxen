import type { ReactNode } from "react";
import { Literal, ScopeState, Severity, Text } from "../components/marks";
import { Facts, Section } from "../components/page";
import { Table, type Column } from "../components/table";
import { list, plural, text, unchecked } from "../format";
import { Link, paths } from "../router";
import type { Report, ScopeRule } from "../types";
import { Runs, When } from "./engagement";
import { ReportFiles } from "./report-files";

const columns = (...labels: string[]): Column[] => labels.map((label) => ({ label }));
const unitName = (u: { module?: string; unit?: string | null }) => [u.module, u.unit].filter(Boolean).join(" / ");

const joined = (values: unknown[] | null | undefined): ReactNode => {
  if (!values) return undefined;
  const items = list(values);
  return items.length ? items.map((v, i) => <span key={i}>{i > 0 && ", "}<Literal value={v} /></span>) : "None recorded";
};

const Lines = ({ values }: { values: unknown[] }) => (
  <ul className="lines">{values.map((v, i) => <li key={i}><Text value={v} /></li>)}</ul>
);

function Rules({ title, rules, none }: { title: string; rules: ScopeRule[] | undefined; none: string }) {
  const items = list(rules);
  return (
    <div>
      <h3>{title}</h3>
      {!rules ? <p className="empty">Not supplied by the backend.</p>
        : items.length ? <ul className="lines">{items.map((r, i) => <li key={i}><Literal value={r.value} /></li>)}</ul>
        : <p className="empty">{none}</p>}
    </div>
  );
}

function Scope({ scope }: { scope: NonNullable<Report["scope"]> }) {
  const changed = list(scope.changed_since);
  return (
    <>
      {changed.length > 0 && (
        <p className="notice">The scope rules have changed since {changed.length === 1 ? "this run" : "these runs"}: {joined(changed)}. Results from before the change may no longer apply.</p>
      )}
      <p>Exclusions always win.</p>
      <div className="grid gap-x-8 sm:grid-cols-2">
        <Rules title="Excluded" rules={scope.excludes} none="No rule excludes anything." />
        <Rules title="Included" rules={scope.includes} none="No rule includes anything." />
      </div>
    </>
  );
}

function Summary({ summary }: { summary: NonNullable<Report["summary"]> }) {
  const lines = list(summary.lines);
  const changes = list(summary.changes?.lines);
  return (
    <>
      {summary.stale_warning && <p className="notice"><Text value={summary.stale_warning} /></p>}
      {lines.length ? lines.map((l, i) => <p key={i}><Text value={l} /></p>) : <p className="empty">No summary recorded.</p>}
      <h3>Changes between runs</h3>
      {changes.length ? <Lines values={changes} />
        : <p className="empty">{summary.changes?.no_changes ? "No changes recorded." : "No comparison recorded."}</p>}
    </>
  );
}

const CONTENTS = [
  ["scope", "Scope"], ["summary", "Summary"], ["about", "About"], ["hosts", "Hosts"], ["ports", "Ports"],
  ["services", "Services"], ["web", "Web"], ["enumeration", "Enumeration"], ["surface", "Attack surface"],
  ["coverage", "Checks"], ["follow-up", "Follow-up"], ["runs", "Runs"], ["limitations", "Limitations"], ["files", "Report files"],
] as const;

export function Target({ report, slug, target }: { report: Report; slug: string; target: string }) {
  const { scope, summary, target: about, investigation } = report;
  // An empty section means little if nothing ran, so it says that instead.
  const none = (words: string) => (about?.checked === false ? `${unchecked(scope?.state)}.` : words);
  const result = (id: string) => (
    <Link href={paths.results(slug, target, `?finding=${encodeURIComponent(id)}`)}><Literal value={id} /></Link>
  );

  const hosts = list(report.hosts?.entries);
  const ports = list(report.ports?.entries);
  const services = list(report.services?.entries);
  const endpoints = list(report.web?.endpoints);
  const resources = list(report.web?.resources);
  const screenshots = list(report.web?.screenshots);
  const units = list(report.enumeration?.families).flatMap((f) => list(f.units).map((u) => ({ family: f.family, ...u })));
  const areas = list(report.attack_surface?.areas);
  const coverage = report.coverage;
  const checks = list(coverage?.families).flatMap((f) => list(f.items).map((c) => ({ family: f.family, ...c })));
  const steps = list(investigation?.steps);
  const runs = list(about?.runs);
  const limits = list(report.limitations?.entries);
  const incomplete = list(report.limitations?.incomplete_units);
  const moduleLimits = list(report.limitations?.module_limitations);

  return (
    <>
      <nav aria-label="On this page" className="contents">
        <ul>{CONTENTS.map(([id, label]) => <li key={id}><a href={`#${id}`}>{label}</a></li>)}</ul>
      </nav>

      <Section id="scope" title="Scope" supplied={!!scope}>{scope && <Scope scope={scope} />}</Section>

      <Section id="summary" title="Summary" supplied={!!summary}>{summary && <Summary summary={summary} />}</Section>

      <Section id="about" title="About this target" supplied={!!about}>
        {about && (
          <Facts items={[
            ["Kind", about.kind && <Literal value={about.kind} />],
            ["Status", about.status && <Literal value={about.status} />],
            ["Source", about.source && <Literal value={about.source} />],
            ["Registered", about.created_at && <When at={about.created_at} />],
            ["Host names", joined(about.hostnames)],
            ["Operating system, guessed", joined(about.os_guesses)],
          ]} />
        )}
      </Section>

      <Section id="hosts" title="Hosts" supplied={!!report.hosts} empty={!hosts.length && none("No hosts recorded.")}>
        <Table caption="Hosts" columns={columns("Address", "Status", "Method", "Host names", "Operating system")}
          rows={hosts.map((h, i) => ({
            key: String(i),
            cells: [<Literal value={h.address} />, <Literal value={h.status} />, <Literal value={h.method} />, joined(h.hostnames), joined(h.os)],
          }))} />
      </Section>

      <Section id="ports" title="Ports" supplied={!!report.ports}>
        {ports.length ? (
          <>
            <p className="note">
              {report.ports?.open ?? "Unknown number"} open, {report.ports?.uncertain ?? "unknown number"} uncertain. Checked means that a service was identified on the port.
            </p>
            <Table caption="Ports with scope" columns={columns("Port", "State", "Service", "Scope")}
              rows={ports.map((p, i) => ({
                key: String(i),
                cells: [
                  <Literal value={`${text(p.protocol)}/${text(p.port)}`} />,
                  <><Literal value={p.state} />{p.uncertain && ", uncertain"}</>,
                  p.service ? <Literal value={p.service} /> : "Not identified",
                  <ScopeState scope={p.scope} checked={p.checked} />,
                ],
              }))} />
          </>
        ) : <p className="empty">{none("No ports recorded.")}</p>}
        {list(report.ports?.coverage).map((c, i) => (
          <p key={i} className="note">
            <Literal value={c.protocol} />: {c.scanned ? "scanned" : "not scanned"}{c.profile && <>, profile <Literal value={c.profile} /></>}
          </p>
        ))}
      </Section>

      <Section id="services" title="Services" supplied={!!report.services} empty={!services.length && none("No services recorded.")}>
        <Table caption="Services" columns={columns("Port", "Service", "Product", "Banner", "Confidence")}
          rows={services.map((s, i) => {
            const product = [s.product, s.version, s.extrainfo].filter(Boolean).join(" ");
            return {
              key: String(i),
              cells: [
                <Literal value={s.service} />, <Literal value={s.name} />,
                product ? <Text value={product} /> : "Not identified",
                s.banner ? <Literal value={s.banner} /> : "None recorded",
                s.confidence ? <Text value={s.confidence} /> : "Not supplied",
              ],
            };
          })} />
      </Section>

      <Section id="web" title="Web" supplied={!!report.web} empty={!endpoints.length && !resources.length && !screenshots.length && none("No web content recorded.")}>
        {endpoints.length > 0 && (
          <Table caption="Web endpoints" columns={columns("Address", "Status", "Title", "Server", "Cookie")}
            rows={endpoints.map((e, i) => ({
              key: String(i),
              cells: [
                <Literal value={e.url} />, <Literal value={e.status} />,
                e.title ? <Text value={e.title} /> : "None recorded", e.server ? <Text value={e.server} /> : "None recorded",
                e.set_cookie ? <Literal value={e.set_cookie} /> : "None recorded",
              ],
            }))} />
        )}
        {resources.length > 0 && (
          <>
            <h3>Paths</h3>
            <Table caption="Web paths" columns={columns("Path", "Status")}
              rows={resources.map((r, i) => ({ key: String(i), cells: [<Literal value={r.path} />, <Literal value={r.status} />] }))} />
          </>
        )}
        {screenshots.length > 0 && (
          <>
            <h3>Screenshots</h3>
            <p className="note">Described only. The images cannot be opened here.</p>
            <ul className="lines">{screenshots.map((s, i) => <li key={i}>{s.description ? <Text value={s.description} /> : "No description recorded"}</li>)}</ul>
          </>
        )}
      </Section>

      <Section id="enumeration" title="Enumeration" supplied={!!report.enumeration} empty={!units.length && none("Nothing recorded.")}>
        {units.map((u, i) => (
          <article key={i} className="entry">
            <h3><Literal value={unitName(u)} /></h3>
            <p className="note"><Literal value={u.family} />{u.description && <>: <Text value={u.description} /></>}</p>
            {u.summary && <p><Text value={u.summary} /></p>}
            {list(u.observations).length > 0 && (
              <ul className="lines">
                {list(u.observations).map((o, j) => (
                  <li key={j}><Text value={o.key} />: <Literal value={o.value} />{o.url && <span className="sub"><Literal value={o.url} /></span>}</li>
                ))}
              </ul>
            )}
            {list(u.limitations).length > 0 && <Lines values={list(u.limitations)} />}
            {u.evidence_count !== undefined && <p className="note">{plural(u.evidence_count, "evidence file")}, not shown here.</p>}
          </article>
        ))}
      </Section>

      <Section id="surface" title="Attack surface" supplied={!!report.attack_surface} empty={!areas.length && none("Nothing recorded.")}>
        {report.attack_surface?.note && <p className="note"><Text value={report.attack_surface.note} /></p>}
        <Table caption="Attack surface by category" columns={columns("Category", "Services", "Looked at by", "Highest severity", "Results")}
          rows={areas.map((a, i) => ({
            key: String(i),
            cells: [
              <Literal value={a.category} />,
              joined(a.services && list(a.services).map((s) => s.service)),
              list(a.enumerated_by).length ? list(a.enumerated_by).map((m, j) => (
                <span key={j} className="line"><Literal value={m.module} />{m.completed === true ? ", completed" : m.completed === false ? ", not completed" : ""}</span>
              )) : "No module",
              a.highest_severity ? <Severity value={a.highest_severity} /> : "No results",
              list(a.findings).length ? list(a.findings).map((id, j) => <span key={id}>{j > 0 && ", "}{result(id)}</span>) : "None",
            ],
          }))} />
      </Section>

      <Section id="coverage" title="Checks" supplied={!!coverage} empty={!checks.length && none("No checks recorded.")}>
        {coverage?.open !== undefined && (
          <p>{coverage.open} of {plural(checks.length, "check")} still open. <span className="note">Open means failed, incomplete, needing follow-up or out of date. Checks that were not run are not counted as open.</span></p>
        )}
        <Table caption="Checks with their latest outcome" columns={columns("Check", "Family", "Outcome", "Duration")}
          rows={checks.map((c, i) => ({
            key: String(i),
            cells: [
              <Literal value={unitName(c)} />, <Literal value={c.family} />,
              <>
                {c.effective || c.outcome ? <Literal value={c.effective ?? c.outcome} /> : "Not supplied"}
                {c.verdict && <span className="sub">Set by an analyst{c.verdict_stale && ", out of date"}. Run outcome: <Literal value={c.outcome} /></span>}
              </>,
              c.duration && c.duration !== "-" ? <Literal value={c.duration} /> : "None",
            ],
          }))} />
      </Section>

      <Section id="follow-up" title="Follow-up by hand" supplied={!!investigation} empty={!steps.length && none("No steps recorded.")}>
        {investigation?.note && <p className="note"><Text value={investigation.note} /></p>}
        <ol className="lines">
          {steps.map((s, i) => (
            <li key={i}>
              <Text value={s.step} />
              <span className="sub"><Severity value={s.severity} /> <Text value={s.why} /> {s.finding && result(s.finding)}</span>
            </li>
          ))}
        </ol>
      </Section>

      <Section id="runs" title="Runs" supplied={!!about?.runs} empty={!runs.length && "No runs yet."}>
        <Runs runs={runs} caption="Runs against this target" />
        <p><Link href={paths.runs(slug, target)}>All runs, with their checks</Link></p>
      </Section>

      <Section id="limitations" title="Limitations" supplied={!!report.limitations}
        empty={!limits.length && !incomplete.length && !moduleLimits.length && "No limitations recorded. This does not mean that everything was checked."}>
        {limits.length > 0 && <Lines values={limits} />}
        {incomplete.length > 0 && (
          <>
            <h3>Incomplete checks</h3>
            <ul className="lines">
              {incomplete.map((u, i) => (
                <li key={i}><Literal value={unitName(u)} />: {u.state ? <Literal value={u.state} /> : "state not supplied"}{u.reason && <>, <Text value={u.reason} /></>}</li>
              ))}
            </ul>
          </>
        )}
        {moduleLimits.length > 0 && (
          <>
            <h3>Limits of single checks</h3>
            <ul className="lines">{moduleLimits.map((u, i) => <li key={i}><Literal value={unitName(u)} />: <Text value={u.text} /></li>)}</ul>
          </>
        )}
      </Section>

      <Section id="files" title="Report files"><ReportFiles slug={slug} target={target} /></Section>
    </>
  );
}
