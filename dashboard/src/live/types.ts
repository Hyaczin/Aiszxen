// Shapes of the live phase (contract, "Live phase" and "Execution"). Everything is optional, as elsewhere.
import { list } from "../format";

export interface Task {
  task_id: string;
  target?: string;
  goal?: string;
  objective?: string | null;
  mode?: string;
  phase?: string | null;
  status?: string;
  stop_requested?: boolean;
  stop_reason?: string | null;
  started_at?: string | null;
  ended_at?: string | null;
  stats?: unknown;
  active?: boolean;
  scope?: string;
  plan?: { subgoals?: { id?: string; label?: string; status?: string; rationale?: string }[]; current?: string | null; version?: number } | null;
  approval_policy?: { always_gated_risks?: string[]; assisted?: string; semi_auto_gated_risks?: string[]; auto_gated_risks?: string[] };
  pending_approvals?: number;
  /** Actions being run right now. */
  running_intents?: number;
  graph_counts?: { nodes?: number; edges?: number };
  last_event_id?: number | string | null;
}
export interface TaskEvent {
  id: number;
  ts?: string;
  level?: string;
  event?: string;
  message?: string | null;
  intent_id?: string | null;
  context?: unknown;
}
export interface Member {
  intent_id: string;
  /** A target of the engagement, a host:port or a URL. */
  target?: string;
  /** The scope of this action's own target (contract, G21). Only "in_scope" can be approved. */
  scope?: string;
  confidence?: unknown;
  rationale?: string | null;
  payload?: unknown;
}
export interface ApprovalGroup {
  type?: string;
  risk?: string;
  steps_to_approve?: number;
  effect?: string | null;
  groupable?: boolean;
  count?: number;
  members?: Member[];
}
export interface Approvals {
  groups?: ApprovalGroup[];
  pending_total?: number;
  job_scope?: string;
}
export interface Decision {
  intent_id: string;
  decision?: string;
  decided_by?: string | null;
  decided_at?: string | null;
  note?: string | null;
  type?: string;
  risk?: string;
  target?: string;
}
export interface Graph {
  nodes?: Record<string, unknown>[];
  edges?: Record<string, unknown>[];
}

const ENDED = ["stopped", "completed", "failed"];
// "budget_exhausted" is deliberately excluded: raising the budget and resuming is allowed.
export const hasEnded = (task: Task | undefined) => ENDED.includes(task?.status ?? "");
/** "stopped" is only ever the server's word. Until then a requested stop is "stopping". */
export const isStopping = (task: Task | undefined) => !!task?.stop_requested && !hasEnded(task);

/**
 * The risk levels that run without asking in this job, or undefined if the server does not say.
 * The floor comes first (contract, G26): `always_gated_risks` wait in every mode. If the server does not report a
 * floor, none is assumed, so the page then shows more as automatic, never less.
 */
export function automaticRisks(task: Pick<Task, "mode" | "approval_policy"> | undefined): string[] | undefined {
  const policy = task?.approval_policy;
  const gated = task?.mode === "assisted" ? { all: RISKS, none: [] as string[] }[policy?.assisted ?? ""]
    : task?.mode === "semi_auto" ? policy?.semi_auto_gated_risks : task?.mode === "auto" ? policy?.auto_gated_risks : undefined;
  if (!Array.isArray(gated)) return undefined;
  const floor = list(policy?.always_gated_risks);
  return RISKS.filter((r) => !gated.includes(r) && !floor.includes(r));
}
const RISKS = ["passive", "active_safe", "active_noisy", "intrusive", "destructive"];

/** Only the server's own word for this action's target counts. Missing and unknown are not "in scope" (S13). */
export const inScope = (member: Member) => member.scope === "in_scope";
