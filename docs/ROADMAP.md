# Roadmap

| # | Milestone | Status |
|---|-----------|--------|
| 1 | Foundation: CLI, engagements, scope, targets, workspaces, SQLite, logging | **done** |
| 2 | Tool management: Parrot tool inventory (APT/dpkg/PATH/pipx/pyenv/go/git), versions, health checks, install plans, nmap `setcap` step | **done** |
| 3 | Orchestrator: module interface, execution states, checkpoints, retries, resume, locks | **done** |
| 4 | Nmap reconnaissance: host discovery, TCP/UDP, service ID, XML parsing | **done** |
| 5 | HTTP: web probe, WhatWeb, EyeWitness, content discovery | **done** |
| 6 | Service enumeration: SMB, DNS, SSH, FTP, LDAP/AD, databases, others | **done** |
| 7 | Assessment: findings, correlation, confidence, investigation paths | **done** |
| 8 | Reporting and history: Markdown/HTML/JSON, run comparison | **done** |
| 9 | Hardening and deployment | **done** |
| 10 | Coverage expansion: host-name hints and accepted vhosts, vhost discovery, AD without credentials, MSRPC, more services ([ARCHITECTURE §20–21](ARCHITECTURE.md#21-milestone-10-implementation-notes)) | **done** |
| 11 | Coverage ledger and engagement report: derived coverage outcomes with analyst verdicts, Coverage section in target reports, engagement-wide report, unit durations in history ([ARCHITECTURE §22–23](ARCHITECTURE.md#23-milestone-11-implementation-notes)) | **done** |
| 12 | Offensive subsystem: goal-driven planner, intent validator, tool adapters, runner and `offensive` CLI ([ARCHITECTURE §24](ARCHITECTURE.md#24-offensive-subsystem)) | **done** |
| 13 | Offensive expansion: web exploitation (`cmd_injection_test`, `rce_command`), post-exploitation (`post_recon`), privilege-escalation enumeration (`local_privesc_check`) and AD attacks (`kerberoast`, `pass_the_hash`, `dcsync`) ([ARCHITECTURE §24](ARCHITECTURE.md#24-offensive-subsystem)) | **done** |
| 14 | Session management: persistent shells (msfrpcd/RPC), reverse-shell handlers, post modules and Metasploit local exploits ([ARCHITECTURE §24](ARCHITECTURE.md#24-offensive-subsystem)) | **done** |
| 15 | Offensive expansion: full-TCP port scan + per-service detect adapters (ftp/smb/snmp/ssh/ldap/mysql/nfs/redis/mongodb/smtp/mssql/rdp/rpc), credential harvesting/validation (incl. FTP/MySQL) with gated hydra brute-force, web form/link discovery feeding sqlmap/commix, and `target refresh` for re-leased box IPs | **done** |
| 16 | Finding-verification gate (confirmed assets → shared `findings` with classification) and a constrained LLM intent proposer behind the validator | **done** |
| 17 | Constrained LLM agent mode: LLM proposer + bounded LLM approver (`offensive.llm.approval_enabled` + `approval_risk_ceiling`); intrusive/destructive stay human | **done** |
| 18 | Authenticated scanning: operator credential store (`credential add`), `auth_required` detection, `authenticated_scan` (HTTP basic-auth re-scan) + service credential validation | **done** |
| 19 | Web depth (XSS): `xss_test` via dalfox against query params and forms (reflected XSS) | **done** |
| 20 | Web knowledge pack + `xxe_test`: declarative technique registry entries (XXE in-band/OOB, PHP filter chains, path traversal, log/mail poisoning, phar deserialisation, type juggling, JWT `alg:none`, prototype pollution, blind XSS, host-header poisoning, rate-limit bypass, `.git` exposure), `xxe_test` intent+adapter, and forward-looking AD/web assessment rules ([attack-paths](knowledge/attack-paths.md)) | **done** |
| 21 | Web knowledge pack wired: `jwt_test` + `deserialization_test` intents; the remaining technique entries consumed by `lfi_test` (PHP filter chains, path traversal, log poisoning), `sqli_test` (type juggling), `xss_test` (blind XSS callback), `ssrf_test` (host-header poisoning) and `content_discovery` (`.git` exposure) | **done** |
| 22 | Host privilege-escalation findings (`OFF-PRIVESC-001`) and the AD credential-graph first tranche: `ad_recon` intent (Kerberos delegation + gMSA), `ad_observation` finding promotion and a written AD safety design (`docs/knowledge/ad-safety-design.md`) | **done** |
| 23 | AD assessment foundation: domain-level data model (migration 0014), identity/username-format generation + CSV import, `ad` CLI (`status/domains/users/groups/computers/coverage/identities`) and BloodHound/bloodyAD/Certipy tool registration | **done** |
| 24 | AD directory assessment: read-only LDAP inventory (`ad inventory`), structured parsers (LDIF, BloodHound.py, Certipy), `ad report` and coverage recording into the domain model | **done** |
| 25 | AD authenticated analysis: headless BloodHound.py collection (objects + memberships) and `certipy find` ADCS assessment, with coverage/relationship recording | **done** |
| 26 | AD relationship depth: trust + Kerberos delegation extraction from BloodHound.py, plus a `bloodyAD get` read-only inspection adapter (coverage) | **done** |
| 27 | AD attack-path graph: ACL/ACE and GPO-link extraction from BloodHound.py (who-can-do-what + GPO mapping) | **done** |
| 28 | AD container/OU hierarchy derivation from BloodHound distinguished names (`contains` edges) | **done** |
| 29 | Gated AD secret disclosure + bounded enrolment: `gmsa_read`/`laps_read` (off-by-default `allow_laps_gmsa_read`) and `adcs_enrol` (off-by-default `allow_adcs_enrolment`) intents, wired with per-technique safety bounds | **done** |
| 30 | AD attack-path analysis (BFS from owned to high-value nodes), deterministic AD findings (`AD-010`..`AD-015` + `ADCS-001`) in `ad report`, offensive-planner unification (`ad owned`/`ad followups`), and `bloodyAD get trusts` parsing | **done** |

## Backlog — non-urgent, maybe later

Not needed for correctness or safety; revisit only if the trigger column fires. The repo is green
(542 tests), `ruff`-clean, and has no TODO markers, import cycles or debug leftovers; the `ad/`
subsystem is already modular (every module < 300 lines).

| Item | Why it's deferred | Revisit when |
|---|---|---|
| Split `offensive/tools/adapters.py` (~2760 lines) into per-category modules (web/services/injection/host-ad/post) behind a facade re-export | Works, tested, already organized into commented sections; a split is churn with bug risk | it grows further, or a new intent family lands |
| Split `offensive/validator.py::_payload` (~395 lines) into per-intent validators | Same as above | bundled with the adapters split |
| Split `offensive/planner.py::_attack`/`_enum` into helpers | Readable enough; pure nicety | bundled with the adapters split |
| Split `offensive/store.py` (~790 lines) into store + graph + evidence | Single class is convenient; no pain yet | it meaningfully exceeds ~1000 lines |
| Enable `isort` (`I`) and `pyupgrade` (`UP`) lints | Mechanical churn / one semantic change; already documented in `pyproject.toml` | a file is touched anyway; or a dedicated style pass |
| Surface the `ad` subsystem in the dashboard (an AD page + `/api/ad/*` endpoints, and persisting `ad` findings into the shared `findings` table) | The `ad` surface is CLI-first and fully works; the dashboard/report surface is *target*-scoped while `ad` is *engagement*-scoped, so dropping `ad` findings into Results needs a domain→target mapping decision first | AD assessment becomes a first-class dashboard workflow |
| Web & API application/operation/role model (application inventory above endpoints; OpenAPI import; role-scoped authorization/business-logic review outcomes) | Endpoints/resources/technologies are already inventoried; the "which operation was reviewed under which role" layer is the gap vs. ARTEX/Strix | Web assessment needs role-specific coverage in the report |
| Host configuration snapshot import for Windows (Microsoft baseline) and Linux (Ubuntu Security Guide / OpenSCAP), with expected/configured/effective values and a link to the AD computer record | Host assessment is currently network-observable + offensive only; no baseline-import workflow | a host-hardening/baseline workflow is wanted |
| Evidence-backed retesting (on re-run: was this control re-reviewed, and is the new evidence comparable) | Run comparison + analyst verdicts exist; "comparable evidence" across runs is not modelled | repeat engagements become the norm |

