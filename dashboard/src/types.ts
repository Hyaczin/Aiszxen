// Shapes from contract/API-CONTRACT.md and contract/sample/.
// Everything is optional on purpose: any section may be empty or missing (contract, "Conventions"),
// and unknown enum values pass through as received (G14).

export const SEVERITIES = ["critical", "high", "medium", "low", "info"] as const;
export type Severity = (typeof SEVERITIES)[number];
export const CONFIDENCES = ["high", "medium", "low"] as const;
export const CLASSIFICATIONS = [
  "confirmed_observation",
  "potential_vulnerability",
  "requires_manual_validation",
  "unverified_hypothesis",
] as const;

export type SeverityCounts = Partial<Record<string, number>>;

export interface EngagementRow {
  slug: string;
  name?: string;
  targets?: number;
  checked_targets?: number;
  open_findings_by_severity?: SeverityCounts;
  last_activity?: string | null;
}
export interface Overview {
  engagements?: EngagementRow[];
}

export interface Run {
  run_id?: string;
  command?: string;
  profile?: string | null;
  status?: string;
  started_at?: string | null;
  ended_at?: string | null;
}
export interface TargetRow {
  canonical: string;
  kind?: string;
  status?: string;
  scope?: string;
  checked?: boolean;
  open_findings_by_severity?: SeverityCounts;
  last_run?: Run | null;
}
export interface EngagementDetail {
  slug?: string;
  name?: string;
  description?: string | null;
  authorisation_ref?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  validity?: string | null;
  max_safety?: string | null;
  scope?: { includes?: ScopeRule[]; excludes?: ScopeRule[] };
  targets?: TargetRow[];
  coverage_summary?: { open?: number; total?: number };
  recent_runs?: Run[];
}

export interface Finding {
  id: string;
  rule_id?: string;
  title?: string;
  severity?: string;
  confidence?: string;
  classification?: string;
  analyst_classification?: string | null;
  analyst_notes?: string | null;
  status?: string;
  location?: string | null;
  where?: string | null;
  description?: string | null;
  impact?: string | null;
  recommendation?: string | null;
  next_steps?: string[];
  evidence?: { run_id?: string; file_count?: number }[];
  details?: Record<string, unknown>;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
}
export type MatrixRow = { severity: string; total?: number } & Partial<Record<string, number | string>>;

export interface ScopeRule {
  action?: string;
  value?: string;
  note?: string | null;
}
export interface Report {
  meta?: { generated_at?: string; framework_version?: string };
  engagement?: { slug?: string; name?: string };
  scope?: {
    state?: string;
    includes?: ScopeRule[];
    excludes?: ScopeRule[];
    /** Ids of runs whose rules differed from the current scope. Empty means unchanged. */
    changed_since?: string[] | null;
  };
  target?: {
    canonical?: string;
    kind?: string;
    status?: string;
    checked?: boolean;
    source?: string;
    created_at?: string;
    hostnames?: string[];
    os_guesses?: string[];
    runs?: Run[];
  };
  hosts?: {
    entries?: { address?: string; status?: string; method?: string; reason?: string; hostnames?: string[]; os?: string[] }[];
  };
  ports?: {
    entries?: {
      protocol?: string; port?: number; state?: string; reason?: string; uncertain?: boolean;
      service?: string | null; scope?: string; checked?: boolean;
    }[];
    coverage?: { protocol?: string; scanned?: boolean; profile?: string | null }[];
    open?: number;
    uncertain?: number;
  };
  services?: {
    entries?: {
      service?: string; address?: string; state?: string; name?: string; product?: string | null; version?: string | null;
      extrainfo?: string | null; confidence?: string; banner?: string | null;
    }[];
  };
  web?: {
    endpoints?: { url?: string; status?: number; title?: string; server?: string; set_cookie?: string }[];
    resources?: { path?: string; status?: number }[];
    screenshots?: { description?: string | null }[];
  };
  enumeration?: {
    families?: {
      family?: string;
      units?: {
        module?: string; unit?: string; description?: string; summary?: string; evidence_count?: number;
        observations?: { key?: string; value?: unknown; url?: string }[]; limitations?: unknown[];
      }[];
    }[];
  };
  findings?: {
    groups?: { classification?: string; label?: string; explanation?: string; entries?: Finding[] }[];
    open_count?: number;
    hypotheses_hidden?: number;
    false_positives?: Finding[];
    not_reproduced?: Finding[];
    last_assessment?: { run_id?: string; at?: string } | null;
  };
  scales?: {
    severity?: string;
    confidence?: string;
    classifications?: { classification?: string; meaning?: string; count?: number }[];
    matrix?: MatrixRow[];
  };
  attack_surface?: {
    areas?: {
      category?: string; services?: { service?: string; banner?: string | null }[];
      enumerated_by?: { module?: string; completed?: boolean }[]; findings?: string[]; highest_severity?: string | null;
    }[];
    note?: string;
  };
  investigation?: {
    steps?: { finding?: string; severity?: string; classification?: string; step?: string; why?: string }[];
    note?: string;
  };
  coverage?: {
    summary?: Record<string, number>;
    open?: number;
    families?: {
      family?: string;
      items?: {
        module?: string; unit?: string | null; outcome?: string; verdict?: string | null; verdict_stale?: boolean;
        effective?: string; duration?: string | null;
      }[];
    }[];
  };
  summary?: {
    lines?: string[];
    stale_warning?: string | null;
    changes?: { lines?: string[]; compared?: unknown[]; no_changes?: boolean };
  };
  limitations?: {
    entries?: unknown[];
    incomplete_units?: { module?: string; unit?: string | null; state?: string; reason?: string | null }[];
    module_limitations?: { module?: string; unit?: string | null; text?: string }[];
  };
}

/** Past runs of a target (contract, "history"). */
export interface HistoryRun extends Run {
  duration_s?: number | null;
  /** What the run counted. The names depend on its command (contract, G35). */
  summary?: Record<string, number> | null;
  evidence_count?: number;
}
export interface RunHistory {
  runs?: HistoryRun[];
}
export interface RunDetail {
  run?: Omit<HistoryRun, "summary"> & { safety_ceiling?: string | null; pinned_address?: string | null; modules?: unknown };
  units?: {
    module_id?: string; unit_key?: string | null; state?: string; attempts?: number;
    started_at?: string | null; ended_at?: string | null; duration_s?: number | null; detail?: string | null;
  }[];
}
export type ComparedRun = Pick<Run, "run_id" | "command" | "profile" | "started_at">;
export interface ComparedCategory {
  compared?: boolean;
  reason?: string;
  from?: ComparedRun;
  to?: ComparedRun;
  notes?: string[];
  protocols?: string[];
  /** The lists of differences. Their names depend on the category. */
  [list: string]: unknown;
}
export interface Comparison {
  mode?: string;
  categories?: Record<string, ComparedCategory | undefined>;
  summary?: { counts?: Record<string, number>; lines?: string[]; compared?: string[]; no_changes?: boolean };
}
export interface ReportFiles {
  directory?: string;
  consolidated_enabled?: boolean;
  exists?: boolean;
  files?: { name?: string; format?: string; size?: number; modified?: string | null }[];
  generate_hint?: string;
}

export interface EvidenceIndex {
  from_report?: { id?: string; kind?: string; sha256?: string; size?: number; description?: string | null }[];
  raw_files?: { id?: string; kind?: string; count?: number }[];
}
