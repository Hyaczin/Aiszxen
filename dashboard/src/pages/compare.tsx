import type { ReactNode } from "react";
import { api, useResource } from "../api";
import { Literal, Severity, Text } from "../components/marks";
import { AsOf, Loaded, PageHead, Section } from "../components/page";
import { list, text } from "../format";
import { Link, paths, useSearch } from "../router";
import type { Comparison, ComparedCategory, ComparedRun } from "../types";
import { When } from "./engagement";

type Entry = Record<string, unknown>;
interface List { key: string; title: string; show: (entry: Entry, result: (id: unknown) => ReactNode) => ReactNode }
const port = (e: Entry) => <Literal value={`${text(e.protocol)}/${text(e.port)}`} />;
const value = (v: unknown) => (v === null || v === undefined || v === "" ? "none" : <Literal value={v} />);
/** Severity keeps its gauge, so it is never mistaken for another scale. */
const step = (field: string, v: unknown) => (field === "severity" && typeof v === "string" ? <Severity value={v} /> : value(v));

/** What changed in one entry. Only fields that the contract names are shown. */
const changed = (...fields: string[]) => (e: Entry) => {
  const changes = (e.changes ?? {}) as Record<string, { before?: unknown; after?: unknown } | undefined>;
  return fields.filter((k) => changes[k]).map((k) => (
    <span key={k} className="sub">{k.replace("_", " ")}: {step(k, changes[k]!.before)} to {step(k, changes[k]!.after)}</span>
  ));
};
const serviceChanges = changed("name", "product", "version", "extrainfo", "tunnel");
const endpointChanges = changed("status_code", "title", "server", "location");
const resultChanges = changed("severity", "confidence", "classification");
// Addresses from the data are text, never links. They come as plain strings.
const address = (e: unknown) => <Literal value={typeof e === "string" ? e : "Not supplied"} />;
const service = (e: Entry) => {
  const product = [e.product, e.version, e.extrainfo].filter(Boolean).map(text).join(" ");
  return <><Literal value={e.service} />: {value(e.name)}{product && <>, <Text value={product} /></>}{e.tunnel ? <>, through <Literal value={e.tunnel} /></> : null}</>;
};
const technology = (e: Entry) => <><Text value={e.name} /> {e.version ? <Literal value={e.version} /> : "(version not known)"}<span className="sub"><Literal value={e.endpoint} /></span></>;
const finding: List["show"] = (e, result) => (
  <>{result(e.id)} <Text value={e.title} /><span className="sub"><Severity value={text(e.severity)} /> Confidence {value(e.confidence)}, {value(e.classification)}, {value(e.where)}</span></>
);

/** The lists of each category (contract, G30 and G34). */
const CATEGORIES: { key: string; title: string; lists: List[] }[] = [
  { key: "ports", title: "Ports", lists: [
    { key: "opened", title: "Open in the later run only", show: (e) => <>{port(e)}, <Literal value={e.state} /></> },
    { key: "closed", title: "Open in the earlier run only", show: port },
    { key: "state_changed", title: "State changed", show: (e) => <>{port(e)}: {value(e.before)} to {value(e.after)}</> },
  ] },
  { key: "services", title: "Services", lists: [
    { key: "new", title: "In the later run only", show: service }, { key: "removed", title: "In the earlier run only", show: service },
    { key: "changed", title: "Changed", show: (e) => <><Literal value={e.service} />{serviceChanges(e)}</> },
  ] },
  { key: "web", title: "Web", lists: [
    { key: "endpoints_new", title: "Endpoints in the later run only", show: address }, { key: "endpoints_removed", title: "Endpoints in the earlier run only", show: address },
    { key: "endpoints_changed", title: "Endpoints changed", show: (e) => <><Literal value={e.url} />{endpointChanges(e)}</> },
    { key: "technologies_new", title: "Technologies in the later run only", show: technology }, { key: "technologies_removed", title: "Technologies in the earlier run only", show: technology },
    { key: "technologies_changed", title: "Technologies changed", show: (e) => <><Text value={e.name} />: {value(e.before)} to {value(e.after)}<span className="sub"><Literal value={e.endpoint} /></span></> },
    { key: "resources_new", title: "Paths in the later run only", show: address }, { key: "resources_removed", title: "Paths in the earlier run only", show: address },
  ] },
  { key: "findings", title: "Results", lists: [
    { key: "new", title: "In the later run only", show: finding }, { key: "not_reproduced", title: "Not reproduced in the later run", show: finding },
    { key: "changed", title: "Changed", show: (e, result) => <>{result(e.id)} <Text value={e.title} />{resultChanges(e)}</> },
  ] },
];

function Side({ run, slug, target }: { run: ComparedRun | undefined; slug: string; target: string }) {
  if (!run?.run_id) return <>a run that was not named</>;
  return <><Link href={paths.run(slug, target, run.run_id)}><Literal value={run.run_id} /></Link> (<Literal value={run.command} />, <When at={run.started_at} />)</>;
}

function Category({ data, lists, slug, target }: { data: ComparedCategory; lists: List[]; slug: string; target: string }) {
  // Without a comparison there is only a reason. Empty lists would look like "nothing changed".
  if (data.compared !== true) return <p className="empty">Not compared{data.reason ? <>: <Text value={data.reason} /></> : ". No reason supplied"}.</p>;
  const filled = lists.filter((l) => list(data[l.key] as Entry[]).length > 0);
  const missing = lists.filter((l) => !Array.isArray(data[l.key]));
  const notes = list(data.notes);
  const result = (id: unknown) => (id ? <Link href={paths.results(slug, target, `?finding=${encodeURIComponent(text(id))}`)}><Literal value={id} /></Link> : "No id");
  return (
    <>
      <p>From <Side run={data.from} slug={slug} target={target} /> to <Side run={data.to} slug={slug} target={target} />.</p>
      {list(data.protocols).length > 0 && <p className="note">Protocols compared: <Literal value={list(data.protocols).join(", ")} /></p>}
      {notes.length > 0 && <div className="notice"><ul className="lines">{notes.map((n, i) => <li key={i}><Text value={n} /></li>)}</ul></div>}
      {filled.map((l) => {
        const entries = list(data[l.key] as Entry[]);
        return (
          <div key={l.key}>
            <h3>{l.title} <span className="count">{entries.length}</span></h3>
            <ul className="lines">{entries.map((e, i) => <li key={i}>{l.show(e, result)}</li>)}</ul>
          </div>
        );
      })}
      {!filled.length && <p className="empty">No difference found{missing.length ? " in what was compared" : " between these two runs"}.</p>}
      {missing.length > 0 && <p className="note">Not compared: {missing.map((l) => l.title.toLowerCase()).join(", ")}. The check behind a list may not have finished in both runs.</p>}
    </>
  );
}

/** What differs between two runs. Each category may compare other runs, because not every run looks at everything. */
export default function Compare({ slug, target }: { slug: string; target: string }) {
  const search = useSearch();
  const resource = useResource<Comparison>(api.compare(slug, target, search));
  const trail = [{ href: paths.overview(), label: "Engagements" }, { href: paths.engagement(slug), label: slug }, { href: paths.target(slug, target), label: target }, { href: paths.runs(slug, target), label: "Runs" }];
  return (
    <>
      <PageHead title="Compare" trail={trail}><AsOf resource={resource} /></PageHead>
      <p><Link href={paths.runs(slug, target)}>Choose other runs</Link></p>
      <Loaded resource={resource} what="the comparison" notFound="This target or one of these runs is not known.">
        {({ mode, categories, summary }) => {
          const lines = list(summary?.lines);
          const unknown = Object.keys(categories ?? {}).filter((k) => !CATEGORIES.some((c) => c.key === k));
          return (
            <>
              <p className="note">{mode === "latest" ? "For each part, the two latest runs that looked at it." : mode === "explicit" ? "The two runs that were chosen, the earlier first." : "How the runs were chosen was not supplied."} A difference can also come from a run that looked at less. Masked by the redactor.</p>
              <Section id="summary" title="Summary" supplied={!!summary}>
                {!list(summary?.compared).length ? <p className="empty">Nothing could be compared. See the reasons below.</p>
                  : lines.length ? <ul className="lines">{lines.map((l, i) => <li key={i}><Text value={l} /></li>)}</ul>
                  : <p className="empty">{summary?.no_changes ? "No difference found in what was compared" : "No summary recorded for what was compared"}: <Literal value={list(summary?.compared).join(", ")} />.</p>}
              </Section>
              {CATEGORIES.map((c) => (
                <Section key={c.key} id={c.key} title={c.title} supplied={!!categories?.[c.key]}>
                  {c.key === "findings" && <p className="note">These are the engine's own assessments. A classification by an analyst is not part of the comparison.</p>}
                  {categories?.[c.key] && <Category data={categories[c.key]!} lists={c.lists} slug={slug} target={target} />}
                </Section>
              ))}
              {unknown.length > 0 && <p className="note">Not shown, because this interface does not know them: <Literal value={unknown.join(", ")} /></p>}
            </>
          );
        }}
      </Loaded>
    </>
  );
}
