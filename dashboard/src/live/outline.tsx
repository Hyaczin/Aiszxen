import { useEffect, useState } from "react";
import { Literal, Severity } from "../components/marks";
import { Table } from "../components/table";
import { plural } from "../format";
import { kindWord, type Item, type Link } from "./nodes";

/** The same facts as the graph, as a list. New rows wait until the person asks, so nothing moves while reading. */
export function Outline({ items, links, loaded }: { items: Item[]; links: Link[]; loaded: boolean }) {
  const [upTo, setUpTo] = useState(items.length);
  // The first rows appear by themselves. Later ones do not.
  useEffect(() => {
    if (upTo === 0 && items.length) setUpTo(items.length);
  }, [upTo, items.length]);
  const names = new Map(items.map((i) => [i.id, i.label]));
  const from = new Map<string, Link[]>();
  for (const l of links) from.set(l.to, [...(from.get(l.to) ?? []), l]);
  const fresh = items.length - upTo;
  if (!items.length) return <p className="empty">{loaded ? "No items discovered yet. Items, and actions you approve, will appear here." : "Not loaded yet."}</p>;
  return (
    <>
      <p className="note">Items and actions as a list. The graph shows the same information.</p>
      <Table caption="Items and actions of this job" columns={[{ label: "Name" }, { label: "Kind" }, { label: "State" }, { label: "Comes from" }]}
        rows={items.slice(0, upTo || items.length).map((i) => ({
          key: i.id,
          cells: [
            <>
              <Literal value={i.label} />
              {i.payload !== null && typeof i.payload === "object" && Object.keys(i.payload).length > 0 && <details><summary>Details</summary><Literal value={i.payload} /></details>}
            </>,
            i.severity ? <>{kindWord(i.kind)} <Severity value={i.severity} /></> : kindWord(i.kind), <StateWord value={i.state} />,
            from.has(i.id) ? from.get(i.id)!.map((l, n) => <span key={n} className="line"><Literal value={names.get(l.from)} />{l.relation && <>, <Literal value={l.relation} /></>}</span>) : "Start",
          ],
        }))} />
      {fresh > 0 && <button type="button" onClick={() => setUpTo(items.length)}>{plural(fresh, "new row")}. Show</button>}
    </>
  );
}

export const StateWord = ({ value }: { value: string | undefined }) =>
  value === "pending_approval" ? <span className="state"><span className="waiting-mark" aria-hidden="true" />Waiting for you</span> : value ? <Literal value={value} /> : <>No state</>;
