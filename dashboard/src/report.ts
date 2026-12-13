import { list } from "./format";
import type { Report } from "./types";

/**
 * Whether any run has completed. The report has no `checked` field for the target itself, so this applies
 * the contract's definition of it ("has any run completed against it") to the report's own run list.
 */
export const reportChecked = (report: Report): boolean | undefined =>
  report.target?.runs ? list(report.target.runs).some((r) => r.status === "completed") : undefined;
