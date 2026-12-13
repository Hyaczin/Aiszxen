import { list, text } from "../format";
import type { Graph } from "./types";

// Nodes and edges as the contract writes them ("GET /api/tasks/{id}/graph").
export interface Item {
  id: string;
  label: string;
  kind?: string;
  state?: string;
  /** For an action, the id of its request. */
  ref?: string;
  severity?: string;
  payload?: unknown;
}
export interface Link {
  from: string;
  to: string;
  relation?: string;
}

const KINDS: Record<string, string> = { goal: "Goal", asset: "Item", intent: "Action", fact: "Fact", finding: "Result" };
export const kindWord = (kind: string | undefined) => (kind ? (KINDS[kind] ?? kind) : "Kind not supplied");
/** An action points at what it acts on and needs. On the page these come first and the action after them. */
const TURNED = ["anchors", "requires"];
const word = (value: unknown) => (value === undefined || value === null || value === "" ? undefined : text(value));

/** Nodes without an id and edges without both ends cannot be drawn. They are counted, not dropped in silence. */
export function readGraph(graph: Graph | undefined): { items: Item[]; links: Link[]; unread: number } {
  let unread = 0;
  const items = list(graph?.nodes).flatMap((n): Item[] => {
    const id = word(n.id);
    if (!id) return unread++, [];
    const payload = n.payload as Record<string, unknown> | null | undefined;
    return [{ id, label: word(n.label) ?? id, kind: word(n.kind), state: word(n.state), ref: word(n.ref_id), severity: n.kind === "finding" ? word(payload?.severity) : undefined, payload }];
  });
  const ids = new Set(items.map((i) => i.id));
  const links = list(graph?.edges).flatMap((e): Link[] => {
    const src = word(e.src);
    const dst = word(e.dst);
    if (!src || !dst || !ids.has(src) || !ids.has(dst)) return unread++, [];
    const relation = word(e.relation);
    return [TURNED.includes(relation ?? "") ? { from: dst, to: src, relation } : { from: src, to: dst, relation }];
  });
  return { items, links, unread };
}

export type Place = { column: number; row: number };
/**
 * Columns by distance from the start, the first free row below everything placed before.
 * A place is given once: `placed` is only ever added to, so nothing moves when the graph grows.
 */
export function placeItems(placed: Map<string, Place>, items: Item[], links: Link[]): Map<string, Place> {
  const parents = new Map<string, string[]>();
  for (const l of links) parents.set(l.to, [...(parents.get(l.to) ?? []), l.from]);
  const next = new Map<number, number>();
  for (const p of placed.values()) next.set(p.column, Math.max(next.get(p.column) ?? 0, p.row + 1));
  const put = (id: string, column: number) => {
    const row = next.get(column) ?? 0;
    placed.set(id, { column, row });
    next.set(column, row + 1);
  };
  let open = items.filter((i) => !placed.has(i.id));
  while (open.length) {
    const later: Item[] = [];
    for (const i of open) {
      const known = (parents.get(i.id) ?? []).filter((p) => p !== i.id);
      if (!known.length) put(i.id, 0);
      else {
        const at = known.map((p) => placed.get(p)?.column).filter((c) => c !== undefined);
        if (at.length) put(i.id, Math.min(...at) + 1);
        else later.push(i);
      }
    }
    // Only a circle is left: start it in the first column.
    if (later.length === open.length) put(later.shift()!.id, 0);
    open = later;
  }
  return placed;
}
