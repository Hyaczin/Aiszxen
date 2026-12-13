/** The redactor's own replacement text (contract, "Redaction model"). Shown as received, never produced here. */
export const MASK = "[REDACTED]";

/** A list, whatever the backend sent: missing, null and wrongly typed sections become empty. */
export function list<T>(value: readonly T[] | null | undefined): T[] {
  return Array.isArray(value) ? value.filter((v) => v !== null && v !== undefined) : [];
}

export function text(value: unknown): string {
  if (value === null || value === undefined) return "";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

/** "2026-12-11 20:14 UTC". Anything that is not a time is shown as received. */
export function time(value: string | Date): string {
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** "1 h 2 min 3 s". Under a minute with one decimal. */
export function elapsed(seconds: number): string {
  const tenths = Math.round(seconds * 10) / 10;
  if (tenths < 60) return `${tenths} s`;
  const s = Math.round(seconds);
  return [[Math.floor(s / 3600), "h"], [Math.floor((s % 3600) / 60), "min"], [s % 60, "s"]].filter(([n]) => n).map(([n, unit]) => `${n} ${unit}`).join(" ");
}

export function bytes(n: number): string {
  if (n < 1024) return plural(n, "byte");
  return n < 1024 ** 2 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1024 ** 2).toFixed(1)} MB`;
}

/** "Not yet checked" is only ever said of something in scope (contract, `checked`). */
export const unchecked = (scope: string | undefined) => (scope === "in_scope" ? "Not yet checked" : "No completed runs");

export const sum = (values: (number | undefined)[]) => values.reduce<number>((a, b) => a + (b ?? 0), 0);
