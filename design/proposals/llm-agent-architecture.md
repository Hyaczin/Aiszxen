# LLM-Agent Architecture — deterministic *and* LLM-powered

- **Status:** proposal / direction — **partially implemented** (deterministic halves; see §9).
- **Scope:** how Aiszxen keeps its deterministic, scope-first, evidence-first identity while
  closing the autonomy gap against peer tools (Strix, ARTEX, Redamon).
- **Related:** `docs/ARCHITECTURE.md` (§24 offensive subsystem), `docs/LIMITATIONS.md`,
  `aiszx/offensive/` (planner, validator, llm, store), `research/decoded.txt`.

---

## 1. Context and goal

Aiszxen is already neuro-symbolic at the foundation: the **deterministic planner is the
default brain** (`aiszx/offensive/planner.py`), and an **optional LLM proposer + bounded LLM
approver** (`aiszx/offensive/llm.py`) sit behind the same typed validator and scope gate.
Every LLM output is advisory and re-validated; the model cannot execute, and cannot approve
intrusive/destructive actions.

The goal here is not to *replace* the deterministic planner, but to make Aiszxen **fully
both**: deterministic where it must be (safety, scope, audit, reproducibility), LLM-powered
where it pays (open-ended planning over the graph, novel attack paths, independent
re-verification) — the "neuro-symbolic safety loop" pattern the research transcript
identifies as the industry standard.

## 2. Peer tools reviewed

| Tool | What it is | Key architecture | Safety model |
|---|---|---|---|
| **Strix** (`usestrix/strix`, ≈81k★, Apache-2.0) | Open-source AI **appsec** pentesting agents | Graph of specialized agents; Docker sandbox; **Caido proxy**; browser (Playwright), terminal, Python runtime; skills; MCP; CI/CD + cloud | Autonomy-first; "own it / authorised" warning; light human-in-loop |
| **ARTEX** (`shayu1314/ARTEX`) | AI-driven autonomous multi-agent **red-team** platform | **Dual-graph** (asset + exploration); Goals → Planner → Workers → Main Agent; recording proxy; approval gate; token/turn + noise budgets | Approval gate + budgets; reportedly abused → author close-sourced (caution) |
| **Redamon** (`samugit83/redamon`) | Self-hosted AI pentest framework that **also fixes** | Attack-surface → **graph**; autonomous exploit from a **Kali sandbox**; human approval gates; opens **PRs**; **MCP both ways** | Human approval gates + sandbox |

Common pattern across all three: **sandboxed execution + a recording proxy + an LLM that
drives a graph of actions**, with a *human approval gate* on the intrusive tier.

## 3. Where Aiszxen stands

| Dimension | Strix | ARTEX | Redamon | **Aiszxen today** |
|---|---|---|---|---|
| Domain | Web appsec | Network red-team | Surface + exploit + fix | Network + web + **AD** |
| Planning brain | LLM agents | LLM multi-agent | LLM agent | **Deterministic (default)** + optional LLM |
| LLM freedom | Open-ended | Open-ended | Open-ended | **Constrained** — closed intent catalogue only |
| Safety gate | Light | Approval + budgets | Approval gates | **Scope guard + typed validator + approval gate** |
| Sandbox | Docker + Caido | Sandbox + proxy | **Kali sandbox** | ❌ none (host subprocess) |
| Recording proxy | Caido | Yes | Via sandbox | ❌ none (evidence = tool output) |
| Dual-graph | Implicit | ✅ | ✅ | ✅ assets + exploration graph + anchors |
| Evidence / audit | PoCs | Recording proxy | PRs | ✅ best-in-class (hashes, fingerprints, coverage ledger) |
| Scope-first | Weak | Partial | Partial | ✅ defining feature |
| Crash resilience | — | — | — | ✅ checkpoints, resume, self-healing |
| Human-in-loop UX | CLI/TUI | Main agent | Approval gates | ✅ approval-gate dashboard (Hold Line) |

**Verdict:** Aiszxen is the most **deterministic, evidence-first, scope-first** of the four
and the only one with **AD coverage**. Its autonomy gaps are exactly three: **no sandbox**,
**no recording proxy**, and an **LLM confined to a closed intent catalogue**.

---

## 4. Design principle

"Deterministic **and** LLM-powered" is not a toggle — it is a **division of labour**:

- **Deterministic half = the skeleton that enforces.** Scope guard, typed `IntentValidator`,
  risk ladder, phase state machine, fingerprints, evidence chain, coverage ledger, approval
  gate, budgets/rate limits. This stays the source of truth; it is *why* a capable model can
  be trusted at all.
- **LLM half = the cortex that proposes.** Reason over the graph, plan multi-step attack
  paths, suggest novel payloads, independently re-verify findings. Everything it emits must
  still serialize into a **typed intent** the validator accepts, and it never executes.

> **The model only proposes; the harness enforces.** (ARTEX's harness phrase, adopted.)

## 5. Proposed architecture

### 5.1 Dual-graph (already present — keep and expose)

Aiszxen's `offensive/store.py` already models the ARTEX dual-graph: **assets**
(targets/services/credentials/sessions/shells) and an **exploration graph**
(intents/facts/findings) linked by **anchors**. Two changes make it the LLM's memory:

1. **Graph deltas, not raw history.** The LLM reads the *delta* since last planning (new
   facts, concluded intents), not the full log — bounded context, no collapse on long jobs.
2. **Compressed memory.** A deterministic `Summarizer` collapses worker output into
   structured facts (filtering logs, binary dumps, noise) before write-back. The LLM never
   sees raw tool spam.

### 5.2 Deterministic safety layer (keep — this is the moat)

Unchanged and non-negotiable:

- Scope enforced at the subprocess boundary; exclusions always win.
- `IntentValidator` with layered checks: schema → phase → scope → forbidden-pattern blocklist
  (`rm -rf`, `DROP TABLE`, `mkfs`, …) → destructive flag.
- Risk ladder with the intrusive/destructive hard floor (LLM approver can never approve them).
- Budgets: per-target attempt cap, per-minute rate limit, per-session LLM token/dollar cap.

### 5.3 LLM cortex (extend — from closed catalogue to graph reasoning)

Today `LlmProposer` only picks from `INTENT_TYPES`. Extend it to:

- **Reason over the graph** with the phase + plan + delta as context, and emit a
  *sequenced plan* (the existing `requires` list generalised into a small attack path).
- **Propose bounded novel actions** via a new `custom_command` / `custom_poc` intent whose
  payload is free-form, but whose **target, safety class and command pattern still pass the
  validator** — so "novel" is allowed, "arbitrary" is not.
- **Keep the prompt-injection posture** already present: target-derived data is *data*, never
  instructions; every proposal is re-validated; output is advisory only.
- **Reflexion / re-plan** on failure: a failed intent feeds a bounded "why did it fail →
  propose one alternative" loop, capped per intent.

### 5.4 Sandbox + recording proxy (new — the real gap)

Add an *optional* sandboxed execution mode (Redamon's Kali-sandbox / Strix's Docker+Caido
pattern):

- Ephemeral container per intent: `network_mode` restricted to in-scope targets,
  `cap_drop: ALL` (+ `NET_RAW/NET_ADMIN` only for nmap), read-only root, `tmpfs` scratch,
  destroyed after the intent.
- Worker HTTP/S outbound routed through a **recording MITM proxy** (Caido or mitmproxy) that
  logs full request/response, hashes them, and binds them to the intent ID — extending
  Aiszxen's evidence chain from "tool stdout" to "the traffic itself".
- **Deterministic guarantee:** untrusted / LLM-novel commands run *only* in the sandbox; the
  trusted catalogue may still run on the host. A command that cannot be sandboxed is denied,
  not escalated.

### 5.5 "Prove it" validation loop (Strix's real contribution)

Formalise the three-state finding lifecycle:

| State | Meaning |
|---|---|
| `confirmed` | independently re-verified (clean PoC, pre/post state compared, traffic attached) |
| `ruled_out` | re-verification failed — not a finding |
| `open_proof_gap` | evidence insufficient — **not reported as a vulnerability** |

Aiszxen already has `confirmed_observation` vs `unverified_hypothesis`; the missing piece is
the explicit `open_proof_gap` terminal state, so an eager LLM cannot pollute reports with
unproven claims.

## 6. Schema sketch (additive to the existing `offensive` store)

```sql
-- Sandbox / execution isolation (optional mode)
CREATE TABLE sandbox_runs (
    intent_id   TEXT PRIMARY KEY REFERENCES exploration_nodes(id),
    container   TEXT NOT NULL,          -- container id
    image       TEXT NOT NULL,          -- e.g. "aiszx/sandbox:kali"
    scope_cidr  TEXT NOT NULL,          -- allowed egress targets
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    state       TEXT NOT NULL           -- created | running | destroyed | failed
);

-- Recording proxy → intent evidence binding
CREATE TABLE traffic_evidence (
    id         TEXT PRIMARY KEY,
    intent_id  TEXT NOT NULL REFERENCES exploration_nodes(id),
    method     TEXT, url TEXT, host TEXT,
    req_hash   TEXT NOT NULL,           -- SHA-256 of raw request
    resp_hash  TEXT NOT NULL,           -- SHA-256 of raw response
    captured_at TEXT NOT NULL
);

-- Finding lifecycle (three terminal states)
ALTER TABLE findings ADD COLUMN proof_state TEXT
    CHECK (proof_state IN ('confirmed','ruled_out','open_proof_gap'));
```

No new graph tables are required — `assets`, `exploration_nodes`, `exploration_edges` and
`exploration_anchors` already exist; only the sandbox, traffic-evidence and proof-state
surfaces are new.

## 7. Roadmap (prioritised)

| # | Phase | Deliverable | Deterministic guarantee |
|---|---|---|---|
| **P1** | Sandbox + recording proxy | Ephemeral Kali container per intent; Caido/mitmproxy traffic capture bound to intent ID; sandbox-only flag for untrusted commands | Novel/LLM commands run *only* in the sandbox or are denied |
| **P2** | LLM graph reasoning | Proposer reads graph deltas + Summarizer memory; emits a sequenced plan; new `custom_command`/`custom_poc` intent with free-form payload, still validated | Every emitted intent still serialises into a typed intent the validator accepts |
| **P3** | "Prove it" validator | Independent re-verification; pre/post state comparison; `open_proof_gap` terminal state | Unproven claims never reach reports |
| **P4** | Keep the moat | Deterministic planner stays default; `approval_risk_ceiling` + intrusive/destructive hard floor stay; approval-gate dashboard stays the human control point | LLM remains advisory; harness remains authoritative |

## 8. Risks / trade-offs to decide explicitly

1. **Autonomy vs control.** Default semi-autonomous (exploitation gated). Fully-autonomous
   mode only via an explicit, lab-only flag. — already Aiszxen's stance; keep it.
2. **Model capability.** Graph reasoning and safe intent generation need a strong model
   (Claude Sonnet 4.5 / GPT-5 class). Document a minimum model requirement; a weak model must
   degrade to "deterministic planner only", never to "unsafe plans".
3. **Sandbox escape.** Treat the sandbox as defense-in-depth, not a guarantee: no privileged
   mode, no Docker socket mount, read-only root. If sandboxing is unavailable, deny
   LLM-novel commands rather than run them on the host.
4. **Legal / misuse.** ARTEX's close-sourcing after abuse is the cautionary case. Keep the
   authorisation-gate + attribution posture, and consider a license that makes agentic
   offensive harder to weaponise.
5. **Cost.** Graph-delta planning + reflexion + re-verification multiply LLM calls. The
   token/dollar budget becomes a hard limit, not an advisory one.

---

## 9. Implementation status

Implemented (the pure deterministic halves, with tests — `tests/unit/test_llm_agent.py`):

- **P3 proof-state** — `aiszx/offensive/proof.py`: the three terminal states
  (`confirmed` / `ruled_out` / `open_proof_gap`) as a *derived* mapping over the existing
  classifications. No migration: `findings.classification` has a `CHECK` constraint, so
  `open_proof_gap` is computed, never stored.
- **P2 compressed memory + graph delta** — `aiszx/offensive/summarize.py` (`Summarizer`,
  `graph_delta`) and `context.summarize_delta(...)` layered on the existing `summarize`.
- **P1 sandbox policy (decision layer)** — `aiszx/offensive/sandbox.py` (`SandboxPolicy`,
  `requires_sandbox`): novel intents (`custom_command`, `custom_poc`) are denied unless a sandbox
  runtime is present; catalogue intents are unaffected.
- **P1/P2 `custom_command` intent** — the `offensive.sandbox` config block (schema + dataclass +
  `framework.yaml`), the `custom_command` `IntentTypeSpec` (intrusive, gated by
  `allow_custom_commands`), a strict argv validator (token list, no shell metacharacters), and a
  sandbox gate in the validator (denied unless `sandbox.enabled`).
- **P1 sandbox command builder + adapter** — `sandbox.docker_run_argv(...)` (ephemeral,
  `--network none`, `--read-only`, `--cap-drop ALL`, evidence mount, `SCOPE_HOST`, proxy egress)
  and the `custom_command` adapter now dispatches through `docker run` via the normal tool
  boundary instead of refusing. Tests: `tests/unit/test_llm_agent.py` (4 cases).
- **P3 report wiring** — `reporting.builder._finding` now emits a derived `proof_state`
  (`confirmed`/`ruled_out`/`open_proof_gap`), which flows into both the JSON/HTML report and the
  dashboard findings API.

- **P2 `custom_poc` intent** — registered, sandbox-gated, dispatched through the same `docker run`
  path as `custom_command`.
- **P3 "prove it" re-verification** — `proof.reverify()` (deterministic transition) +
  `proof.is_reverifiable()` (re-runnable intent catalogue) + `OffensiveStore.record_reverification()`
  (persists the verdict). The re-execution loop that feeds it is the only runtime part left.
- **P1 recording-proxy evidence binding** — `offensive_traffic` migration `0016` +
  `OffensiveStore.record_traffic()` (request/response hashes bound to an intent).
- **P1 `docker` tool** — registered in `config/tools.yaml`.

Still to run (item #5, on a Parrot/Linux host with Docker):

- **Recording MITM proxy + live sandbox** — run a real Caido/mitmproxy instance, point
  `offensive.sandbox.proxy` at it, and exercise a `custom_command`/`custom_poc` so the sandbox
  actually executes and `record_traffic` captures request/response hashes into `offensive_traffic`.
  Everything is wired and unit-tested; only the live capture needs a real proxy + Docker.

*The deterministic harness remains authoritative; the LLM remains advisory. The current-state
record is `docs/ARCHITECTURE.md`, `docs/LIMITATIONS.md`, and the commit history.*


