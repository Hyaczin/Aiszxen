import { MASK, text } from "../format";
import { Literal } from "../components/marks";
import { riskGroupMax, riskPosition, riskSteps } from "../styles/tokens";
import type { ApprovalGroup, Member } from "./types";

// The rules of direction-01.md 8.4. They belong to the names and no setting moves them.
const known = (risk: string | undefined): risk is string => !!risk && Object.hasOwn(riskPosition, risk);

/** The stricter of our own table and the server's number. A group always has a confirmation. */
export function stepsToApprove(risk: string | undefined, grouped: boolean, server?: number): 1 | 2 | 3 {
  const own = known(risk) ? riskSteps[risk]! : 3;
  return Math.min(3, Math.max(own, grouped ? 2 : 1, server ?? 1)) as 1 | 2 | 3;
}

const masked = (value: unknown) => text(value).includes(MASK);

/** Why these requests cannot be decided together, or undefined if they can. */
export function whyNotGrouped(group: ApprovalGroup, members: Member[]): string | undefined {
  const max = known(group.risk) ? riskGroupMax[group.risk]! : 0;
  if (!max) return "Requests of this risk level are always decided one at a time.";
  if (group.groupable !== true) return "The server does not allow these requests to be decided together.";
  if (members.length > max) return `More than ${max} requests of this risk level cannot be decided together.`;
  if (members.some((m) => !m.target || masked(m.target))) return "A target is missing or masked, so these are decided one at a time.";
  if (members.some((m) => JSON.stringify(m.payload) !== JSON.stringify(members[0]!.payload))) return "The actions differ, so they are decided one at a time.";
  return undefined;
}

/** What has to be typed for the third step: the target, or a short code if the target cannot be typed. */
export function wordToType(member: Member): string {
  const target = member.target ?? "";
  return target && target.length <= 40 && !masked(target) ? target : member.intent_id.slice(-6);
}

const ABOUT: Record<string, string> = {
  passive: "Lowest of five risk levels.",
  active_safe: "Second of five. The word “safe” is part of the backend's name. It is not a promise.",
  active_noisy: "Third of five. The highest level that can be allowed to run automatically.",
  intrusive: "Fourth of five. Always needs your decision.",
  destructive: "Highest of five. Always needs your decision, with typing.",
};
export const aboutRisk = (risk: string | undefined) =>
  known(risk) ? ABOUT[risk]! : risk ? "Risk not recognised. Treated like the highest level." : "Risk not supplied. Treated like the highest level.";

/** A neutral outlined plate with the word and the number. Never a gauge, never a colour (design-system.md 4.7). */
export function Risk({ value, full }: { value: string | undefined; full?: boolean }) {
  const position = known(value) ? riskPosition[value]! : undefined;
  return (
    <span className="risk">
      <span className={position !== undefined && position <= 3 ? "plate" : "plate plate-strong"}>Risk {position ?? "?"}{position && (full ? " of 5" : <span className="sr-only"> of 5</span>)}</span>{" "}
      {value ? <Literal value={value} /> : "not supplied"}
    </span>
  );
}
