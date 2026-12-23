# Aiszxen — Project Brain / Session Notes

> A single, human-readable memory of **what Aiszxen is and what has been done and
> implemented across the development sessions** so far. Compiled from the git history
> (136 commits), `docs/ROADMAP.md` (30 milestones), `docs/ARCHITECTURE.md`, the
> `design/` proposal set, and the current source tree. Not a spec — a summary you can
> re-read to get back up to speed.

---

## 1. What it is

**Aiszxen** is a modular reconnaissance, enumeration and assessment framework for
*authorised* penetration testing (HTB Academy / labs) on **Parrot Security OS**.
Tagline: *"Survey, excavate, assay: reconnaissance, enumeration and bounded,
approval-gated exploitation."*

- **Python 3.11+**, runtime deps kept minimal: **PyYAML + Jinja2**; **pytest** for dev.
- CLI entry point: `pentest.py` → `aiszx.cli.main:main()`.
- Data in **SQLite** (WAL, single-writer thread), evidence on disk, offline-first.
- It assists a **human tester**: automates scope/target bookkeeping, workspaces,
  reconnaissance, enumeration, evidence handling and reporting. The goal-driven
  **offensive** subsystem proposes bounded, validated actions but **never runs anything
  intrusive or destructive without explicit approval**.

**Rebrand note:** the project began as "Aiszx" and was rebranded to **Aiszxen** when the
offensive subsystem landed (commit `a8c4702`).

---

## 2. Current state snapshot

| Aspect | State |
|---|---|
| Releases | tags `v1.1.0`, `v1.1.1`, `v1.2.0`, `v1.2.1`, `v1.2.2` (README badge shows v1.2.2) |
| Commits | 136 on `main` |
| Milestones | **all 30 marked done** in `docs/ROADMAP.md` |
| Tests | 481 test functions across 37 test files (roadmap cites "542 tests" incl. parametrised) |
| Lint | `ruff`-clean (`F E4 E7 E9 W B`); no TODO markers / import cycles / debug leftovers |
| Backend | `aiszx/` package, ~11 subsystems |
| Frontend | `dashboard/` — React + Vite + TypeScript GUI (parallel workstream, see §8) |
| Docs | README + `docs/` (architecture, install, deploy, config, tools, roadmap, limitations, usage) |

---

## 3. Milestones — the shape of the work

### 3.1 Foundations → reporting (Milestones 1–9, releases up to v1.0.0)

1. **Foundation** — CLI skeleton, layered config, scope engine, identity normalisation,
   workspace generation/repair, SQLite + migration 0001, logging.
2. **Tool management** — `config/tools.yaml` registry, inventory (PATH/dpkg/pipx/go/cargo/
   git/venv), version parsing, health checks, install *plans* with confirmation, nmap
   `setcap` step.
3. **Orchestrator** — module ABC, registry discovery, ToolRunner (scope guard at the
   subprocess boundary, process groups, timeouts, redaction, streaming capture),
   planner/DAG, executor, state machine, checkpoints, fingerprints, retries, locks,
   startup reconciliation, `resume`, graceful shutdown.
4. **Nmap recon** — host discovery, TCP/UDP ports, service ID, XML parser, classifier +
   `service_map.yaml`, profiles, `--resume`.
5. **HTTP** — web probe (stdlib), WhatWeb, EyeWitness, content discovery, Nikto,
   endpoints/resources/technologies, vhost handling.
6. **Service enumeration** — SMB, DNS, SSH, FTP, LDAP/AD, MSSQL/MySQL/PostgreSQL, NFS,
   SNMP, SMTP, RDP, WinRM; observations emitted for each.
7. **Assessment** — rule engine over observations, rule library (SMB signing, anonymous
   FTP/LDAP/SMB, exposed DB, directory listing, Exploit-DB version hypotheses),
   severity/confidence, finding fingerprints, `assess`.
8. **Reporting & history** — data model, Markdown/HTML/JSON renderers (15 sections),
   redaction, evidence index, `history`, `compare`.
9. **Hardening & deployment** — `install.sh`, integration tests against local services,
   kill/resume chaos tests, deployment checklist.

### 3.2 Coverage & reporting depth (Milestones 10–11)

10. **Coverage expansion** — hostname hints (`hints`, `hints accept`), vhost discovery,
    `dns.ad_srv`, `rpc.endpoints` (rpcdump), `dns.dnsrecon`, info-only NSE for
    Redis/MongoDB/Memcached/Elasticsearch/rsync/Docker/WinRM.
11. **Coverage ledger & engagement report** — derived coverage outcomes with analyst
    verdicts (`coverage list|mark`), Coverage section in target reports, engagement-wide
    `report --all`, unit durations in `history`.

### 3.3 Offensive subsystem (Milestones 12–19)

12. **Offensive core** — deterministic goal-driven planner, typed intent validator, tool
    adapters, runner, `offensive` CLI.
13. **Offensive expansion** — web exploitation (`cmd_injection_test`, `rce_command`),
    post-exploitation (`post_recon`), privesc enumeration (`local_privesc_check`), AD
    attacks (`kerberoast`, `pass_the_hash`, `dcsync`).
14. **Session management** — `msfrpcd`/RPC client, reverse-shell handlers, post modules,
    Metasploit local exploits.
15. **Offensive depth** — full-TCP port scan + per-service detect adapters (ftp/smb/snmp/
    ssh/ldap/mysql/nfs/redis/mongodb/smtp/mssql/rdp/rpc), credential harvesting/validation
    with gated hydra brute-force, web form/link discovery feeding sqlmap/commix,
    `target refresh`.
16. **Finding-verification gate** — confirmed assets promoted to shared `findings`;
    constrained LLM intent proposer behind the validator.
17. **Constrained LLM agent mode** — LLM proposer + bounded LLM approver
    (`offensive.llm.approval_enabled` + `approval_risk_ceiling`); intrusive/destructive
    stay human.
18. **Authenticated scanning** — operator credential store (`credential add`),
    `auth_required` detection, `authenticated_scan` (basic-auth re-scan), service
    credential validation.
19. **Web depth (XSS)** — `xss_test` via dalfox against query params and forms.

### 3.4 Web knowledge pack & AD first tranche (Milestones 20–22)

20. **Web knowledge pack + `xxe_test`** — `config/techniques.yaml` (17 declarative
    techniques), `xxe_test` intent+adapter, forward-looking AD/web assessment rules.
21. **Knowledge pack wired** — `jwt_test`, `deserialization_test`, and remaining
    techniques consumed by `lfi_test`, `sqli_test`, `xss_test`, `ssrf_test`,
    `content_discovery`.
22. **Host privesc findings + AD graph first tranche** — `OFF-PRIVESC-001`, `ad_recon`
    intent, `ad_observation` promotion, AD safety design doc.

### 3.5 Active Directory assessment (Milestones 23–30)

23. **AD foundation** — domain-level data model (migration 0014), identity/username
    generation + CSV import, `ad` CLI, BloodHound/bloodyAD/Certipy registration.
24. **AD directory** — read-only LDAP inventory, structured parsers (LDIF, BloodHound.py,
    Certipy), `ad report`, coverage recording.
25. **AD authenticated analysis** — headless BloodHound.py collection + `certipy find`
    ADCS, coverage/relationship recording.
26. **AD relationship depth** — trust + Kerberos delegation extraction, `bloodyAD get`
    inspection.
27. **AD attack-path graph** — ACL/ACE and GPO-link extraction from BloodHound.py.
28. **AD container/OU hierarchy** — derived from distinguished names (`contains` edges).
29. **Gated AD secret disclosure + enrolment** — `gmsa_read`/`laps_read` and `adcs_enrol`,
    off-by-default and per-technique bounded.
30. **AD attack-path analysis** — BFS from owned → high-value nodes, deterministic findings
    (`AD-010`..`AD-015` + `ADCS-001`), planner unification (`ad owned`/`ad followups`).

---

## 4. Code layout (`aiszx/` package)

| Subsystem | Purpose |
|---|---|
| `targets/` | engagements, identity normalisation, scope engine + store, resolver, workspaces |
| `tools/` | tool registry, inventory, versions, health checks, install plans, nmap privileges |
| `orchestrator/` | module interface, planner/DAG, executor, toolrunner, state machine, locks, fingerprints, recovery, procutil, settings, runlog |
| `recon/` | nmap driver, range discovery, recon store |
| `parsers/` | nmap XML parser |
| `classify/` | service → category mapping (`service_map.yaml`) |
| `assessment/` | observation→finding rule engine, knowledge, coverage, Exploit-DB hints, model |
| `offensive/` | deterministic planner, typed validator, tool adapters, runner, store+graph, findings gate, optional LLM proposer/approver |
| `ad/` | AD credential graph: domain model, inventory, parsers, store, planner feed, findings, identity, paths |
| `reporting/` | report builder, engagement report, compare, redaction, render, templates |
| `cli/` | `main`, output helpers, and `commands/*` (one module per command family) |
| `app.py` | application assembly / dependency wiring |

**Key cross-cutting design decisions (from `ARCHITECTURE.md` §1):**

- **Scope is enforced at the subprocess boundary** — every `Command` declares its targets
  and the `ToolRunner` re-validates against engagement scope immediately before execution.
  Exclusions always win.
- **Engagement-scoped identity** — targets live under `engagements/<e>/targets/<t>/`
  (a `default` engagement keeps the simple `target add <ip>` flow working). HTB IP reuse
  across labs is handled by scoping identity to the engagement.
- **Observations layer** — typed facts (`smb.signing=not_required`) are the contract
  between enumeration and assessment; rules consume observations, not raw text.
- **Fingerprints** — config/input SHA-256 fingerprints make resume and `compare` reliable.
- **Resume** continues the same run; each attempt writes its own `attempt-NN/` dir so
  nothing is ever overwritten; `--force` creates a new run.
- **Minimal deps** — everything but PyYAML/Jinja2/pytest from the stdlib.

## 5. Safety model

Five safety classes (the engine uses `passive`/`active_safe`/`active_noisy`/`intrusive`;
the dashboard's risk scale adds `destructive` and an unknown tier):

| Risk | Approve steps | Group | Auto-run |
|---|---|---|---|
| passive | 1 | up to 20 | if enabled |
| active_safe | 1 | up to 20 | if enabled |
| active_noisy | 2 | up to 10 | if enabled |
| intrusive | 2 | never | never |
| destructive / unknown | 3 (typed) | never | never |

- Nothing runs automatically by default; auto-run is **per job**, starts **off**, can only
  *narrow* the engagement ceiling, and never covers intrusive/destructive.
- The deterministic planner is the **default brain**; an optional LLM may *suggest*
  (proposer) and, only with `approval_enabled`, *approve* at/below `approval_risk_ceiling`
  — but every suggestion still passes the typed validator + scope gate, and intrusive/
  destructive stay human.

## 6. Offensive subsystem (intent catalogue)

The goal-driven `offensive` runner chains the full blackbox attack path:

- **Recon** — `port_scan` (full TCP), `http_probe` (web probe + link/form discovery).
- **Enumeration** — `content_discovery`, `vuln_scan`, `service_enum` plus per-service detect
  adapters (`ftp_enum`, `smb_enum`, `snmp_enum`, `ssh_enum`, `ldap_enum`, `mysql_enum`,
  `nfs_enum`, `redis_enum`, `mongodb_enum`, `smtp_enum`, `mssql_enum`, `rdp_enum`,
  `rpc_enum`), nuclei and gobuster.
- **Vuln discovery** — nuclei, sqlmap, commix, web-injection detectors for XSS/SSTI/LFI/
  SSRF/NoSQLi (`xss_test`, `nosqli_test`, `lfi_test`, `ssrf_test`, `sqli_test`, `xxe_test`,
  `jwt_test`, `deserialization_test`, `cmd_injection_test`), plus file-upload (`upload_test`)
  and IDOR (`idor_test`).
- **Exploitation** — `rce_command`, Metasploit `check`/`run`, credential reuse, `web_login`
  for form-based authenticated scanning.
- **Post-exploitation** — `post_recon`, `local_privesc_check`, `windows_privesc_check`,
  `ssh_privesc_check`, `mimikatz_dump`, `mattermost_harvest`, `hash_crack`, `reverse_shell`,
  `post_session`, `local_exploit`.
- **AD attacks** — `kerberoast`, `dcsync`, `pass_the_hash`, plus gated `gmsa_read`,
  `laps_read`, `adcs_enrol`.
- **Brute force** — opt-in, double-confirmed hydra (`ftp/ssh/smb/mysql`), gated behind
  `offensive.allow_bruteforce` + wordlist, with a lockout/DoS disclaimer.

Everything lands in an **exploration graph** with evidence; confirmed assets are promoted
to the shared `findings` table through the finding-verification gate.

## 7. Active Directory subsystem (`aiszx/ad/`)

- **Data model** (migration 0014): `ad_domains`, `ad_objects`, `ad_relationships`,
  `ad_coverage` — the domain-level credential graph.
- **CLI**: `ad status|domains|users|groups|computers|coverage|identities|inventory|report`.
- **Collectors** (on `ad inventory`): read-only LDAP inventory; headless BloodHound.py
  (objects, memberships, trusts, Kerberos delegation, ACLs/DACLs, GPO links, OU/container
  hierarchy); `certipy find` ADCS; `bloodyAD get` inspection.
- **Attack-path analysis** (Milestone 30): BFS from owned principals to high-value targets,
  deterministic findings `AD-010`..`AD-015` + `ADCS-001` rendered in `ad report`, and
  offensive-planner unification (`ad owned` / `ad followups`).
- **Blocked (deliberately, per `docs/knowledge/ad-safety-design.md`):** destructive/forging
  techniques — ACL/DACL **write** abuse, RBCD/S4U write + impersonation, cross-domain
  trust impersonation, NTLM/Kerberos relay — pending an explicit per-technique design.

## 8. Dashboard (parallel workstream, `dashboard/`)

A self-hosted web GUI over the existing engine, built as a **separate workstream** from the
CLI milestones.

- **Stack:** React + Vite + TypeScript + Tailwind + Motion; React Flow for the exploration
  graph; offline-first, bundled fonts, light + dark themes (dark default).
- **Backend seam:** FastAPI over the orchestrator + `ReportBuilder.build()` JSON model,
  with SSE/WebSocket for live run state; documented in `dashboard/contract/API-CONTRACT.md`
  with JSON samples and a stand-in dev API (`dashboard/dev/`).
- **Built so far:**
  - **Read-only phase** — Overview, Engagement, Target, Results, Evidence, Reports, Scope.
  - **Live phase** — live view (exploration graph, streaming log/console, activity stream),
    the approval queue (grouped review by set), and Stop — built 2026-12-13 against a
    stand-in backend, **not yet released** (release gate still applies).
  - **Management phase** — engagements/targets/scope forms, classify results, run history,
    run-to-run compare, report-file locations, live read-only console.
- **Safety hardening found while building:** CSRF/rebinding guard, scope-widening `repin`
  fix (S1–S3), per-action scope on approvals (G21), always-gated risk floor in policy
  (G26), and a long contract-gap list (G1–G35) resolved across commits.
- **Status:** implemented and browser-tested (`dashboard/.browser-check/*.png`), but the
  live/approval/Stop phase has **not been run on a real job** and is not released; the
  release gate in `design/proposals/roadmap.md` phase 2 still applies.

## 9. Design proposals (`design/`)

The dashboard went through a formal design process before/during the build:

- `project-brief.md` — brief for the dashboard (personality, audience, constraints).
- `proposals/direction-01..03.md`, `design-system.md`, `design-tokens.json`, `pages.md`,
  `motion-spec.md`, `tech-and-budget.md`, `roadmap.md`, `traceability.md` — the approved
  Direction-01 spec (calm, instrument-grade, evidence-first, WCAG 2.2 AA, dark-first).
- `proposals/decision.md` — the owner's approval rounds: read-only phase approved first;
  live/approval/Stop built later (round 4, 2026-12-13) but **not released**; management
  forms/console/classify/compare approved after being built (round 5).
- `proposals/handoff.md` — the traceable build status: which edits (E1–E19) and contract
  gaps (G1–G35) are resolved, and what is still open.

## 9a. Brand / identity (updated 2026-12-23)

The logo was redesigned while keeping the geology theme and the full strata palette
(sandstone `#efe9de`, tan `#d9b98a`, ochre `#bf7f45`, burnt sienna `#8c4f33`, slate `#3f4a52`).

- **Old mark:** a *faulted anticline* — strata folded into an "A" with an unconformity crossbar.
- **New mark:** a **contour eye** — concentric topographic/survey rings read as an iris, with a
  slate **xenolith** shard as the pupil. The concept ties both halves of the name: **Aisz ≈ eyes**
  (recon/*survey*) and **xen ≈ xenolith** (a foreign rock fragment embedded in host rock = the
  intruder found in the layers). Direction chosen after mocking up xenolith, core-sample and three
  eye variants; the "contour eye (1C)" won for its calm, instrument-grade read.
- **Files changed** (branch `brand-contour-eye`, fast-forward merged to `main`, commits `a42aa0d` +
  README cache-bust `8133170`):
  - `docs/assets/logo.svg` — contour eye in the sandstone tile.
  - `docs/assets/social-preview.svg` + `.png` — tile swapped; PNG re-rendered at 1280×640 via
    headless Chrome (this box has no rsvg/inkscape/cairo; the PATH `convert` is Windows' NTFS tool).
  - `dashboard/public/icon.svg` — favicon recut as a two-ring + pupil glyph (robust at 16px).
    `dashboard/dist/icon.svg` is gitignored and rebuilds on `npm run build`.
  - `README.md` — logo `src` carries `?v=2` to bust GitHub's camo image cache (bump the number on
    future logo changes).
- **Manual step still outstanding:** GitHub's **Settings → Social preview** card is a manual upload;
  it does *not* read `social-preview.png` from the repo. Upload that file there to refresh the
  shared-link card.

## 10. Current limitations & backlog

From `docs/LIMITATIONS.md` and `docs/ROADMAP.md` (backlog). The repo is green and `ruff`-clean.

**Notable limitations:**

- Rules are a curated starting set; severity doesn't model business context.
- Version-based hypotheses (Exploit-DB) are noisy — opt out with `--no-exploitdb`.
- Redaction is pattern-based and deliberately broad.
- Authenticated scanning is HTTP basic-auth + service credential validation only.
- No user enumeration / guessing except host names under accepted domains.
- Objectives `ad`/`credentials`/`custom` don't yet filter the planner (only `web` narrows).
- No automatic retry of failed intents yet (`requeue_failed` exists, runner doesn't drive it).
- Web form testing covers SQLi/CMDi/XSS; SPA/JS-rendered content and some techniques still
  knowledge-only (`mail_poisoning_lfi`, `rate_limit_header_bypass`).
- The AD credential-graph is *read + secret-disclosure*; destructive/forging techniques
  are blocked pending design.

**Backlog (non-urgent, "maybe later"):**

- Split `offensive/tools/adapters.py` (~2760 lines) and `offensive/store.py` (~790 lines).
- Enable `isort` (`I`) and `pyupgrade` (`UP`) lints.
- Surface the `ad` subsystem in the dashboard (needs a domain→target mapping decision).
- Web & API application/operation/role model; host config snapshot import; evidence-backed
  retesting.

## 11. Development environment notes

- **Dev on Windows, runtime on Parrot OS.** Core code uses `pathlib`; POSIX-only calls are
  confined to the abstracted runner/locking layers. Unit tests run on both; integration
  tests are Linux/Parrot-only (`@pytest.mark.integration`).
- **Run:** `pentest.py` (see README quick start). **Tests:** `pytest` (37 files, 481 test
  functions). **Lint:** `ruff check`.
- **Data lives in XDG dirs** (`~/.local/share/aiszx`, `~/.config/aiszx`), kept on the VM's
  local disk to avoid SQLite-locking issues on shared folders.
- **`.continue/`** holds project-level assistant config: `rules/hands-free-operation.md`
  (operate without asking for approval; reserve questions for non-local/irreversible acts)
  and an `mcpServers/` stub.

## 12. Deterministic + LLM-powered direction (implemented, P1–P9)

Aiszxen is neuro-symbolic at the foundation: the **deterministic planner is the default brain**,
with an optional **LLM proposer + bounded LLM approver** (`aiszx/offensive/llm.py`) kept behind the
typed validator and scope gate. A review of peers (**Strix**, **ARTEX**, **Redamon**) found Aiszxen
leads on determinism, scope-first, evidence and **AD coverage**, and lagged only on the autonomy
surface — which the `design/proposals/llm-agent-architecture.md` roadmap (P1–P9) has now closed:

- **P1 sandbox** — `offensive.sandbox` config (`enabled`/`image`/`proxy`/`network`),
  `sandbox.docker_run_argv` (none/bridge/host, proxy host translation, upper+lower-case proxy env),
  `docker` tool registered.
- **P2 LLM graph reasoning** — `custom_command`/`custom_poc` intents (sandbox-gated, strict argv),
  `Summarizer`/`graph_delta` (`summarize.py`), `context.summarize_delta`, and a manual
  `offensive propose` command.
- **P3 "prove it"** — `proof.py` (`proof_state`/`reverify`/`is_reverifiable`), `proof_state` in
  report output, `store.reverifiable_findings` + `Planner.reverify` (validation phase) +
  `runner._close_reverification` (closes `open_proof_gap` on re-run outcome).
- **P4 the moat** — deterministic planner stays the default; the intrusive/destructive hard floor
  stays (relaxed only by P9's explicit opt-in).
- **P5/P6 self-correction** — `Planner.reflect` + `runner._reflect` (requeue failed intents + LLM
  alternatives); failure errors surfaced in `context.summarize`.
- **P8 exploration** — `Planner.explore`, a last-chance LLM pass when planning stalls.
- **P9 hands-free** — `offensive.allow_intrusive_auto` (requires `sandbox.enabled`; destructive stays
  human) lifts the intrusive approval floor in auto mode.
- **Recording-proxy evidence** — `offensive_traffic` (migration `0016`) + `record_traffic` + the
  mitmproxy addon/import under `contrib/mitmproxy-record/`.

Remaining (operational, not code): the live mitmproxy capture + `docker run` sandbox path work
end-to-end on Parrot; benchmarking against XBOW/ARTEMIS-class agents is the open credibility gap.

---

*This brain note is a summary of the record. The authoritative detail lives in
`docs/ARCHITECTURE.md` (design + milestone notes), `docs/ROADMAP.md` (milestone table),
`docs/LIMITATIONS.md`, and the commit history.*




