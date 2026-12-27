"""Typed records and safety rules for the offensive subsystem.

No shell strings cross this boundary. An intent carries a validated, typed payload; adapters turn
that payload into an argv list. The LLM (when enabled) may only propose intent *candidates*; every
candidate passes :class:`aiszx.offensive.validator.IntentValidator` before it can be stored.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

from aiszx.assessment.model import FindingDraft

# Task lifecycle -------------------------------------------------------------
CREATED = "created"
RUNNING = "running"
WAITING_APPROVAL = "waiting_approval"
STOPPED = "stopped"
COMPLETED = "completed"
FAILED = "failed"
BUDGET_EXHAUSTED = "budget_exhausted"
# ``budget_exhausted`` is deliberately NOT terminal: it means "you have spent your configured
# budget", and the recovery is to raise it and ``continue``/``resume`` from the already-discovered
# graph instead of starting over. Stopping, completing or failing are the true terminal states.
TERMINAL_TASK_STATES = (COMPLETED, FAILED, STOPPED)
ACTIVE_TASK_STATES = (CREATED, RUNNING, WAITING_APPROVAL)

# Intent lifecycle -----------------------------------------------------------
PROPOSED = "proposed"
PENDING_APPROVAL = "pending_approval"
APPROVED = "approved"
INTENT_RUNNING = "running"
INTENT_COMPLETED = "completed"
INTENT_FAILED = "failed"
DENIED = "denied"
CANCELLED = "cancelled"
SUPERSEDED = "superseded"
ACTIVE_INTENT_STATES = (PROPOSED, PENDING_APPROVAL, APPROVED, INTENT_RUNNING)
CONCLUDED_INTENT_STATES = (INTENT_COMPLETED, INTENT_FAILED, DENIED, CANCELLED, SUPERSEDED)

# Phases ---------------------------------------------------------------------
PHASES = ("recon", "enum", "attack", "validation", "post", "reporting")
EXECUTABLE_PHASES = ("recon", "enum", "attack", "validation", "post")
PHASE_LABELS = {
    "recon": "Reconnaissance and service confirmation",
    "enum": "Enumeration and attack-surface discovery",
    "attack": "Targeted vulnerability discovery and exploitation checks",
    "validation": "Independent verification of candidate findings",
    "post": "Post-exploitation impact validation (authorised, bounded)",
    "reporting": "Reporting",
}

# Risk -----------------------------------------------------------------------
RISK_ORDER = ("passive", "active_safe", "active_noisy", "intrusive", "destructive")
RISK_RANK = {name: i for i, name in enumerate(RISK_ORDER)}
RISK_LABEL = {
    "passive": "passive: reads public data only",
    "active_safe": "active safe: benign requests, no attack payloads",
    "active_noisy": "active noisy: scanners and crafted inputs; may be logged or rate-limited",
    "intrusive": "intrusive: exploitation, credential use or command execution",
    "destructive": "destructive: may change or delete data; never automatic",
}

# Modes and objectives -------------------------------------------------------
MODES = ("assisted", "semi_auto", "auto")
OBJECTIVES = ("full", "web", "credentials", "ad", "custom")

# Type registry --------------------------------------------------------------

@dataclass(frozen=True)
class IntentTypeSpec:
    name: str
    phase: str
    risk: str
    tool: str | None
    description: str
    requires_approval: bool = False
    enabled_setting: str | None = None   # OffensiveConfig flag that must be true

    @property
    def approval_required(self) -> bool:
        return self.requires_approval or self.risk in ("intrusive", "destructive")


INTENT_TYPES: dict[str, IntentTypeSpec] = {
    spec.name: spec for spec in (
        IntentTypeSpec("port_scan", "recon", "active_noisy", "nmap",
                       "TCP port scan with service/version detection to map the target's open surface."),
        IntentTypeSpec("http_probe", "recon", "active_safe", "curl",
                       "Fetch a URL with curl, record status/headers/body and discover links and forms."),
        IntentTypeSpec("content_discovery", "enum", "active_noisy", "ffuf",
                       "Directory and file discovery against a web root with a bounded wordlist."),
        IntentTypeSpec("vhost_discovery", "enum", "active_noisy", "ffuf",
                       "Fuzz subdomains of a discovered domain to find additional virtual hosts."),
        IntentTypeSpec("vuln_scan", "enum", "active_noisy", "nuclei",
                       "Run selected nuclei templates against a URL; raw matches become candidate findings."),
        IntentTypeSpec("ftp_enum", "enum", "active_noisy", "curl",
                       "Attempt anonymous FTP login and list the top-level directory."),
        IntentTypeSpec("smb_enum", "enum", "active_noisy", "smbclient",
                       "List SMB shares anonymously (no credentials)."),
        IntentTypeSpec("snmp_enum", "enum", "active_noisy", "snmpwalk",
                       "Walk the public SNMP community string for basic system information."),
        IntentTypeSpec("service_enum", "enum", "active_noisy", "nmap",
                       "Run nmap default scripts against the discovered open ports for service/AD enumeration."),
        IntentTypeSpec("ssh_enum", "enum", "active_noisy", "nmap",
                       "Enumerate SSH authentication methods and algorithms (nmap NSE)."),
        IntentTypeSpec("ldap_enum", "enum", "active_noisy", "nmap",
                       "Enumerate LDAP anonymously: rootDSE and a base search (nmap NSE)."),
        IntentTypeSpec("ad_recon", "enum", "active_noisy", "netexec",
                       "Read-only AD credential-graph enumeration (Kerberos delegation, gMSA) over LDAP."),
        IntentTypeSpec("mysql_enum", "enum", "active_noisy", "nmap",
                       "Check MySQL for an empty password and version info (nmap NSE)."),
        IntentTypeSpec("nfs_enum", "enum", "active_noisy", "nmap",
                       "List NFS exports and shares (nmap NSE)."),
        IntentTypeSpec("redis_enum", "enum", "active_noisy", "nmap",
                       "Check Redis for unauthenticated INFO access (nmap NSE)."),
        IntentTypeSpec("mongodb_enum", "enum", "active_noisy", "nmap",
                       "Check MongoDB for unauthenticated access (nmap NSE)."),
        IntentTypeSpec("smtp_enum", "enum", "active_noisy", "nmap",
                       "Enumerate SMTP users via VRFY/EXPN (nmap NSE)."),
        IntentTypeSpec("mssql_enum", "enum", "active_noisy", "nmap",
                       "Check MSSQL for an empty password and version info (nmap NSE)."),
        IntentTypeSpec("rdp_enum", "enum", "active_noisy", "nmap",
                       "Extract RDP NTLM information (nmap NSE)."),
        IntentTypeSpec("rpc_enum", "enum", "active_noisy", "nmap",
                       "List RPC portmapper services (nmap NSE)."),
        IntentTypeSpec("sqli_test", "attack", "active_noisy", "sqlmap",
                       "Bounded sqlmap request testing (never dumps data)."),
        IntentTypeSpec("sqli_dump", "attack", "intrusive", "sqlmap",
                       "Bounded sqlmap --dump of one table (row-capped) to recover credential hashes.",
                       enabled_setting="allow_sqli_dump"),
        IntentTypeSpec("cmd_injection_test", "attack", "active_noisy", "commix",
                       "Test a URL/parameter for command injection with a bounded request profile."),
        IntentTypeSpec("xss_test", "attack", "active_noisy", "dalfox",
                       "Test a URL/parameter for reflected cross-site scripting with a bounded request profile."),
        IntentTypeSpec("ssti_test", "attack", "active_noisy", "tplmap",
                       "Test a URL/parameter for server-side template injection with a bounded request profile."),
        IntentTypeSpec("lfi_test", "attack", "active_noisy", "curl",
                       "Test a URL's query parameters for local file inclusion with a bounded payload set."),
        IntentTypeSpec("ssrf_test", "attack", "active_noisy", "curl",
                       "Test a URL's query parameters for server-side request forgery via an out-of-band callback."),
        IntentTypeSpec("nosqli_test", "attack", "active_noisy", "curl",
                       "Test a login/search endpoint for NoSQL injection with a bounded payload set."),
        IntentTypeSpec("idor_test", "attack", "active_noisy", "curl",
                       "Test a parameter that looks like an object reference for missing per-object authorisation."),
        IntentTypeSpec("xxe_test", "attack", "active_noisy", "curl",
                       "Test an XML endpoint for XML external entity injection via a bounded payload set."),
        IntentTypeSpec("jwt_test", "attack", "active_noisy", "curl",
                       "Test a JWT-protected endpoint for the alg=none signature bypass with a bounded payload set."),
        IntentTypeSpec("deserialization_test", "attack", "active_noisy", "curl",
                       "Test an endpoint that deserialises untrusted data for prototype pollution / phar metadata "
                       "with a bounded payload set."),
        IntentTypeSpec("upload_test", "attack", "active_noisy", "curl",
                       "Upload a marker file to an upload form and check whether it is reachable/executable."),
        IntentTypeSpec("mimikatz_dump", "attack", "intrusive", "netexec",
                       "Dump in-memory credentials/hashes from a Windows host via netexec mimikatz.",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("windows_privesc_check", "attack", "intrusive", "netexec",
                       "Check a Windows host for common privilege-escalation misconfigurations.",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("hash_crack", "attack", "active_safe", None,
                       "Attempt to crack a captured MD5/SHA1 hash offline against a bounded wordlist."),
        IntentTypeSpec("ssh_privesc_check", "attack", "intrusive", "netexec",
                       "Enumerate Linux privilege-escalation paths over SSH (sudo/SUID/caps/docker + strings).",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("mattermost_harvest", "attack", "active_noisy", "curl",
                       "Log into a Mattermost server and harvest credentials from chat posts via its REST API."),
        IntentTypeSpec("exploit_check", "attack", "intrusive", "msfconsole",
                       "Run a Metasploit module's non-exploiting `check` against one host."),
        IntentTypeSpec("exploit_run", "attack", "intrusive", "msfconsole",
                       "Run a Metasploit module with a restricted command payload.",
                       enabled_setting="allow_exploitation"),
        IntentTypeSpec("credential_validation", "attack", "active_noisy", "nxc",
                       "Validate one supplied credential pair against one service; stops on lockout risk."),
        IntentTypeSpec("bruteforce", "attack", "intrusive", "hydra",
                       "Password-guessing brute force against one service (high lockout/DoS risk).",
                       enabled_setting="allow_bruteforce"),
        IntentTypeSpec("authenticated_scan", "enum", "active_noisy", "gobuster",
                       "Re-run content discovery against an authenticated web surface with supplied HTTP basic-auth credentials."),
IntentTypeSpec("web_login", "enum", "active_noisy", "curl",
"Log into a web login form with supplied credentials and capture the session cookie."),
        IntentTypeSpec("lateral_exec", "post", "intrusive", "nxc",
                       "Execute an allow-listed read-only command with validated credentials.",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("kerberoast", "attack", "intrusive", "impacket-getuserspns",
                       "Request service tickets for one account and extract their TGS hashes (Kerberoasting).",
                       enabled_setting="allow_kerberoasting"),
        IntentTypeSpec("pass_the_hash", "post", "intrusive", "netexec",
                       "Authenticate with an NTLM hash and run one allow-listed read-only command.",
                       enabled_setting="allow_pass_the_hash"),
        IntentTypeSpec("dcsync", "post", "intrusive", "impacket-secretsdump",
                       "Replicate credentials from a domain controller (DCSync).",
                       enabled_setting="allow_dcsync"),
        IntentTypeSpec("gmsa_read", "attack", "intrusive", "netexec",
                       "Read a gMSA account's managed password (msDS-ManagedPassword) over LDAP.",
                       enabled_setting="allow_laps_gmsa_read"),
        IntentTypeSpec("laps_read", "attack", "intrusive", "netexec",
                       "Read a computer's LAPS password (ms-Mcs-AdmPwd) over LDAP.",
                       enabled_setting="allow_laps_gmsa_read"),
        IntentTypeSpec("adcs_enrol", "attack", "intrusive", "certipy",
                       "Request a certificate for an operator-specified template/CA to confirm ADCS ESC.",
                       enabled_setting="allow_adcs_enrolment"),
        IntentTypeSpec("rce_command", "post", "intrusive", None,
                       "Execute one allow-listed read-only command through a confirmed RCE vector.",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("post_recon", "post", "intrusive", None,
                       "Run a bounded batch of read-only enumeration commands through a foothold.",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("local_privesc_check", "post", "intrusive", None,
                       "Enumerate local privilege-escalation candidates (SUID, sudo, kernel, capabilities).",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("reverse_shell", "post", "intrusive", None,
                       "Generate a payload and start a reverse-shell handler to obtain a session.",
                       enabled_setting="allow_exploitation"),
        IntentTypeSpec("post_session", "post", "intrusive", None,
                       "Run an allow-listed Metasploit post module against a recorded session.",
                       enabled_setting="allow_post_exploitation"),
        IntentTypeSpec("local_exploit", "post", "intrusive", None,
                       "Run an allow-listed Metasploit local exploit against a session to escalate.",
                       enabled_setting="allow_exploitation"),
        IntentTypeSpec("custom_command", "post", "intrusive", None,
                       "Run a novel, operator/LLM-supplied read-only command against a confirmed foothold "
                       "(sandbox-only; free-form argv, never a shell).",
                       enabled_setting="allow_custom_commands"),
        IntentTypeSpec("custom_poc", "post", "intrusive", None,
                       "Run a novel, operator/LLM-supplied proof-of-concept script against a confirmed "
                       "foothold (sandbox-only; free-form argv, never a shell).",
                       enabled_setting="allow_custom_commands"),
        IntentTypeSpec("persistence", "post", "destructive", None,
                       "Persistence is not implemented and is blocked by default.",
                       enabled_setting="allow_persistence"),
    )
}

SAFE_PHASES = EXECUTABLE_PHASES

SUBGOAL_LADDER = {
    "full": ["map_surface", "gain_foothold", "escalate_privileges"],
    "web": ["map_web_surface", "find_and_confirm_web_vulns"],
    "credentials": ["map_surface", "validate_credentials"],
    "ad": ["map_surface", "enumerate_ad", "move_laterally"],
    "custom": ["map_surface", "gain_foothold", "escalate_privileges"],
}
SUBGOAL_LABELS = {
    "map_surface": "Map the attack surface",
    "map_web_surface": "Map the web attack surface",
    "gain_foothold": "Gain a foothold",
    "find_and_confirm_web_vulns": "Find and confirm web vulnerabilities",
    "validate_credentials": "Validate discovered credentials",
    "enumerate_ad": "Enumerate Active Directory",
    "move_laterally": "Move laterally",
    "escalate_privileges": "Escalate privileges",
}


@dataclass
class SubGoal:
    id: str
    label: str
    status: str = "pending"  # pending | active | done | abandoned
    rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "status": self.status, "rationale": self.rationale}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SubGoal":
        return cls(id=data.get("id", ""), label=data.get("label", data.get("id", "")),
                   status=data.get("status", "pending"), rationale=data.get("rationale", ""))


@dataclass
class TaskPlan:
    subgoals: list[SubGoal] = field(default_factory=list)
    current: str | None = None
    version: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"subgoals": [s.to_dict() for s in self.subgoals], "current": self.current, "version": self.version}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskPlan":
        subgoals = [SubGoal.from_dict(s) for s in (data.get("subgoals") or [])]
        return cls(subgoals=subgoals, current=data.get("current"), version=int(data.get("version", 0)))

    @classmethod
    def initial(cls, objective: str) -> "TaskPlan":
        ladder = SUBGOAL_LADDER.get(objective, SUBGOAL_LADDER["custom"])
        subgoals = [SubGoal(id=sid, label=SUBGOAL_LABELS.get(sid, sid),
                            status="active" if i == 0 else "pending")
                    for i, sid in enumerate(ladder)]
        return cls(subgoals=subgoals, current=subgoals[0].id if subgoals else None)

    def advance(self) -> "TaskPlan":
        for i, s in enumerate(self.subgoals):
            if s.id == self.current and s.status == "active":
                s.status = "done"
                nxt = next((x for x in self.subgoals[i + 1:] if x.status == "pending"), None)
                self.current = nxt.id if nxt else None
                if nxt:
                    nxt.status = "active"
                break
        self.version += 1
        return self


@dataclass
class Task:
    id: str
    engagement_id: str
    target_id: str
    target_name: str
    goal: str
    objective: str
    mode: str
    phase: str
    status: str
    created_at: str
    updated_at: str
    started_at: str | None
    ended_at: str | None
    run_id: str
    run_dir: str
    owner_pid: int | None
    owner_host: str | None
    pinned_address: str | None
    budget: dict[str, Any]
    stats: dict[str, Any]
    stop_requested: bool
    stop_reason: str | None
    error: str | None
    vhosts: list[str] = field(default_factory=list)
    plan: TaskPlan = field(default_factory=TaskPlan)


@dataclass
class Asset:
    id: str
    task_id: str
    kind: str
    key: str
    value: dict[str, Any]
    source_intent_id: str | None
    confidence: str
    sensitive: bool
    first_seen_at: str
    last_seen_at: str


@dataclass
class SessionRecord:
    id: str
    task_id: str
    msf_session_id: str
    host: str
    kind: str
    via: str | None
    opened_at: str
    closed_at: str | None


@dataclass
class Intent:
    id: str
    task_id: str
    type: str
    target: str
    risk: str
    phase: str
    state: str
    payload: dict[str, Any]
    rationale: str
    confidence: str
    source: str
    source_ref: str | None
    requires: list[str]
    anchors: list[str]
    fingerprint: str
    approval_id: str | None
    attempts: int
    lease_owner: str | None
    lease_expires_at: str | None
    result: dict[str, Any]
    error_class: str | None
    error_message: str | None
    created_at: str
    updated_at: str
    started_at: str | None
    ended_at: str | None

    @property
    def spec(self) -> IntentTypeSpec:
        return INTENT_TYPES[self.type]


@dataclass
class IntentCandidate:
    type: str
    target: str
    payload: dict[str, Any]
    rationale: str
    confidence: str = "medium"
    source: str = "heuristic"
    source_ref: str | None = None
    requires: list[str] = field(default_factory=list)
    anchors: list[str] = field(default_factory=list)
    phase: str | None = None

    def fingerprint(self) -> str:
        raw = {"type": self.type, "target": self.target, "payload": self.payload}
        if self.source_ref:
            # Re-verification intents carry ``source_ref`` so they do not dedup against the original
            # action they are independently re-running (they get their own fingerprint + row).
            raw["source_ref"] = self.source_ref
        return hashlib.sha256(
            json.dumps(raw, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()


REVERIFY_REF_PREFIX = "reverify:"


def reverify_ref(finding_id: str) -> str:
    """Marker stored in an intent's ``source_ref`` so a re-verification re-run is distinguishable."""
    return REVERIFY_REF_PREFIX + finding_id


def parse_reverify_ref(source_ref: str | None) -> str | None:
    """Return the finding id if ``source_ref`` is a re-verification marker, else None."""
    if source_ref and source_ref.startswith(REVERIFY_REF_PREFIX):
        return source_ref[len(REVERIFY_REF_PREFIX):]
    return None


@dataclass
class AssetCandidate:
    kind: str
    key: str
    value: dict[str, Any]
    confidence: str = "medium"
    sensitive: bool = False


@dataclass
class FindingCandidate:
    draft: FindingDraft
    intent_id: str | None = None
    asset_keys: list[str] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)


@dataclass
class IntentFact:
    """A single typed fact produced by an adapter (e.g. ``http.status`` or ``credential.validated``)."""

    key: str
    value: Any
    source: str = ""  # intent type that produced the fact


@dataclass
class ExecutionResult:
    ok: bool
    summary: str
    facts: dict[str, Any] = field(default_factory=dict)
    assets: list[AssetCandidate] = field(default_factory=list)
    findings: list[FindingCandidate] = field(default_factory=list)
    error_class: str | None = None
    error_message: str | None = None
    parsed: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)  # {rel_path, kind, description, sensitive}


@dataclass
class ToolInvocation:
    argv: list[str]
    targets: list[str]
    timeout: int
    label: str
    output_files: list[str] = field(default_factory=list)


@dataclass
class ToolOutcome:
    invocation: ToolInvocation
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool
    cancelled: bool
    duration: float
    error: str | None
    stdout_rel: str | None = None
    stderr_rel: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and not self.timed_out and not self.cancelled and self.returncode == 0


@dataclass
class ScopeContext:
    target_canonical: str
    pinned_address: str | None
    is_in_scope: Any  # callable(value: str) -> bool


_SAFE_HOST = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,251}[A-Za-z0-9])?$")
_SAFE_PATH = re.compile(r"^[A-Za-z0-9._~%!$&'()*+,;=:@/?#\-\[\]]{0,2048}$")


def is_safe_host(value: str) -> bool:
    return bool(_SAFE_HOST.fullmatch(value))


def is_safe_path(value: str) -> bool:
    return bool(value.startswith("/") and _SAFE_PATH.fullmatch(value))


def new_intent_id() -> str:
    from aiszx.core.ids import new_id

    return "I-" + new_id()[:12]


def new_task_id() -> str:
    from aiszx.core.ids import new_id

    return "OT-" + new_id()[:8]


def new_asset_id() -> str:
    from aiszx.core.ids import new_id

    return "OA-" + new_id()[:12]


def new_approval_id() -> str:
    from aiszx.core.ids import new_id

    return "AP-" + new_id()[:10]


def new_evidence_id() -> str:
    from aiszx.core.ids import new_id

    return "OE-" + new_id()[:12]


def new_session_id() -> str:
    from aiszx.core.ids import new_id

    return "OS-" + new_id()[:12]
