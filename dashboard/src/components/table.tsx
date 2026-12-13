import type { ReactNode } from "react";

export interface Column {
  /** Plain name. Also the label of each value when rows become blocks on a narrow screen. */
  label: string;
  head?: ReactNode;
  num?: boolean;
}
type Spanned = { span: number; label: string; node: ReactNode };
export type Cell = ReactNode | Spanned;
const isSpanned = (c: Cell): c is Spanned => typeof c === "object" && c !== null && "span" in c;

/**
 * A real table. Below 768px each row becomes a labelled block; the explicit roles keep
 * the table semantics that `display: block` would otherwise remove.
 */
export function Table({ caption, columns, rows }: { caption: string; columns: Column[]; rows: { key: string; cells: Cell[] }[] }) {
  return (
    <table className="table" role="table">
      <caption className="sr-only">{caption}</caption>
      <thead role="rowgroup">
        <tr role="row">
          {columns.map((c) => (
            <th key={c.label} scope="col" role="columnheader" className={c.num ? "num" : undefined}>{c.head ?? c.label}</th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup">
        {rows.map((row) => {
          let at = 0;
          return (
            <tr key={row.key} role="row">
              {row.cells.map((cell, i) => {
                const column = columns[at]!;
                const spanned = isSpanned(cell);
                const label = spanned ? cell.label : column.label;
                at += spanned ? cell.span : 1;
                const inner = (
                  <>
                    <span className="cell-label" aria-hidden="true">{label}</span>
                    <span className="cell-value">{spanned ? cell.node : cell}</span>
                  </>
                );
                return i === 0 ? (
                  <th key={i} scope="row" role="rowheader">{inner}</th>
                ) : (
                  <td key={i} role="cell" colSpan={spanned ? cell.span : undefined} aria-colspan={spanned ? cell.span : undefined}
                    className={spanned ? "spanned" : column.num ? "num" : undefined}>{inner}</td>
                );
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
