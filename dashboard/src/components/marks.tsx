import type { ReactNode } from "react";
import { MASK, text } from "../format";
import { SEVERITIES, type SeverityCounts } from "../types";

/** Any text from the backend. Plain text only, never a link; the redactor's mask gets its own look. */
export function Text({ value, mono }: { value: unknown; mono?: boolean }) {
  const parts = text(value).split(MASK);
  const body = parts.flatMap((p, i) => (i === 0 ? [p] : [<span key={i} className="mask">{MASK}</span>, p]));
  return <span className={mono ? "mono data" : "data"}>{body}</span>;
}

/** A name from the engine, exactly as written. */
export const Literal = ({ value }: { value: unknown }) => <Text value={value} mono />;

function Gauge({ level }: { level: number }) {
  // Four stacked cells, filled from the bottom: critical 4, high 3, medium 2, low 1, info 0.
  const filled = 4 - level;
  return (
    <svg className={`gauge sev-${level + 1}`} width="14" height="20" viewBox="0 0 14 20" aria-hidden="true">
      {[0, 1, 2, 3].map((cell) => (
        <rect key={cell} x="0.5" y={0.5 + cell * 5} width="13" height="4" stroke="currentColor"
          fill={3 - cell < filled ? "currentColor" : "none"} />
      ))}
    </svg>
  );
}

/** Always gauge and word. Never a number. */
export function Severity({ value }: { value: string | null | undefined }) {
  const level = (SEVERITIES as readonly string[]).indexOf(value ?? "");
  if (level < 0) {
    return <span className="sev"><span className="unknown" aria-hidden="true">?</span>{value ? <Literal value={value} /> : "Not supplied"}</span>;
  }
  return <span className="sev"><Gauge level={level} /><span className={`sev-word sev-word-${level + 1}`}>{value}</span></span>;
}

/**
 * A count of results. Zero is written only if something was checked
 * (design-system.md 4.6); otherwise the cell stays empty.
 */
export function Count({ n, severity, checked }: { n: number | undefined; severity: string; checked: boolean | undefined }) {
  if (n === undefined || (n === 0 && checked !== true)) return <span className="sr-only">not known</span>;
  return <span className={n > 0 && severity === "critical" ? "count count-critical" : "count"}>{n}</span>;
}

/** Counts under a severity name this interface does not know. They are shown, not dropped (G14). */
export function OtherSeverities({ counts }: { counts: SeverityCounts | undefined }) {
  const other = Object.entries(counts ?? {}).filter(([k, n]) => !(SEVERITIES as readonly string[]).includes(k) && n);
  if (!other.length) return null;
  return <p className="note">Not recognised: {other.map(([k, n]) => `${k} ${n}`).join(", ")}</p>;
}

type ScopeLook = { mark: ReactNode; words: ReactNode; tone: string };
const box = { width: 14, height: 14, viewBox: "0 0 14 14", fill: "none", stroke: "currentColor", "aria-hidden": true } as const;

function scopeLook(scope: string | undefined, checked: boolean | undefined): ScopeLook {
  const question = <span className="unknown" aria-hidden="true">?</span>;
  if (scope === "out_of_scope") {
    return { tone: "scope-out", words: "Out of scope", mark: <svg {...box}><circle cx="7" cy="7" r="6" /><path d="M3 11 11 3" /></svg> };
  }
  if (scope === "in_scope") {
    if (checked === true) {
      return { tone: "scope-checked", words: "In scope, checked", mark: <svg {...box}><rect x="1" y="1" width="12" height="12" /><path d="M4 7h6" strokeWidth="2" /></svg> };
    }
    if (checked === false) {
      return { tone: "scope-unchecked", words: "In scope, not yet checked", mark: <svg {...box} strokeDasharray="3 2"><rect x="1" y="1" width="12" height="12" /></svg> };
    }
    return { tone: "scope-undecided", words: "In scope. No coverage data.", mark: question };
  }
  if (scope === undefined || scope === null || scope === "undecided") {
    return { tone: "scope-undecided", words: "Scope not decided", mark: question };
  }
  return { tone: "scope-undecided", words: <>Scope not recognised: <Literal value={scope} /></>, mark: question };
}

/** Scope first. "Not yet checked" is only ever said of something in scope. */
export function ScopeState({ scope, checked }: { scope: string | undefined; checked: boolean | undefined }) {
  const look = scopeLook(scope, checked);
  return <span className={`state ${look.tone}`}>{look.mark}<span>{look.words}</span></span>;
}

const RUN_MARKS: Record<string, ReactNode> = {
  completed: <circle cx="7" cy="7" r="5.5" fill="currentColor" />,
  running: <><circle cx="7" cy="7" r="5.5" /><path d="M7 1.5a5.5 5.5 0 0 1 0 11Z" fill="currentColor" /></>,
  failed: <path d="m3 3 8 8M11 3l-8 8" strokeWidth="2" />,
  partial: <><rect x="1.5" y="1.5" width="11" height="11" /><path d="M1.5 7h11v5.5h-11Z" fill="currentColor" /></>,
  interrupted: <rect x="2.5" y="2.5" width="9" height="9" fill="currentColor" />,
};
export function RunStatus({ value }: { value: string | null | undefined }) {
  if (!value) return <>Not supplied</>;
  const mark = RUN_MARKS[value];
  return (
    <span className={`state run-${mark ? value : "unknown"}`}>
      {mark ? <svg {...box}>{mark}</svg> : <span className="unknown" aria-hidden="true">?</span>}
      <Literal value={value} />
    </span>
  );
}
