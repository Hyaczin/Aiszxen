# Current limitations

- **The rules are a curated starting set,** not exhaustive. Add your own with `@rule("ID")` in `aiszx/assessment/rules.py`.
- **Severity** is the rule's default for the finding type; it doesn't model business context. Adjust with analyst notes and classifications.
- **Version-based hypotheses** come from Exploit-DB title matches and are often noisy (distribution backports). Skip them with `--no-exploitdb`, or hide them in reports with `reporting.include_hypotheses: false`.
- **Redaction is pattern-based.** It is deliberately broad but cannot recognise every secret format. Review reports before sharing them outside the engagement, and treat raw evidence as sensitive.
- **The engagement report is an overview.** `report --all` summarises every target and links to the target reports; it does not merge their full detail into one document.
- **Coverage is per module unit.** It shows what Aiszxen ran and what it found, not what a manual tester checked, unless you record that with `coverage mark`.
- **No PDF output.** Print the HTML report to PDF from a browser; the stylesheet has print rules.
- **Authenticated scanning is HTTP basic-auth + service credential validation only.** The `credential` store, `authenticated_scan` (gobuster basic-auth) and `credential_validation` (SMB/SSH/FTP/MySQL/LDAP/WinRM/MSSQL) cover operator-supplied credentials; richer auth (cookies/sessions/OAuth, Kerberos tickets, SNMP communities) is not yet wired.
- **No user enumeration and no guessing** of any kind except host names under accepted domains (no Kerberos/RID user enumeration, no SNMP community or DNS subdomain brute force).
- **Virtual-host discovery** is bounded by its wordlist; ffuf's auto-calibration and the catch-all filter can hide a real site that answers exactly like the default page.
- **dnsrecon** needs version 1.0 or newer (for `--disable_check_recursion` / `--disable_check_bindversion`); older versions fail the unit with a clear message.
- **Screenshots** need EyeWitness's headless browser to work; `--vhost` names can't be screenshotted.
- **Restore is manual** (documented). `backup` covers the whole data directory, not single engagements.
- POSIX permission checks are skipped when running on Windows (development only).

## Offensive subsystem (Milestone 12)

- **The intent catalogue is a starting set** — recon (`port_scan`, `http_probe`); enumeration (`content_discovery`, `vuln_scan`, `service_enum`, plus `ftp_enum`, `smb_enum`, `snmp_enum`, `ssh_enum`, `ldap_enum`, `mysql_enum`, `nfs_enum`, `redis_enum`, `mongodb_enum`, `smtp_enum`, `mssql_enum`, `rdp_enum`, `rpc_enum`); attack (`sqli_test`, `cmd_injection_test`, `exploit_check`, `exploit_run`, `credential_validation`, `bruteforce`, `kerberoast`); post (`rce_command`, `post_recon`, `local_privesc_check`, `reverse_shell`, `post_session`, `local_exploit`, `lateral_exec`, `pass_the_hash`, `dcsync`); and `persistence` (blocked). Add more by extending `aiszx/offensive/models.py` and adding an adapter.
- **Brute force is opt-in and case-specific.** `bruteforce` (hydra, ftp/ssh/smb/mysql) requires `offensive.allow_bruteforce` plus a `bruteforce_wordlist`, and the approver shows a lockout/DoS disclaimer and asks for a second confirmation. It tries only `bruteforce_users`, not a username spray.
- **Web form testing covers SQLi/CMDi/XSS only.** `http_probe` extracts `<form>`s and same-host links (bounded: 10 forms, 20 links, 10 link probes per cycle) and feeds them to sqlmap/commix/dalfox; LFI/RFI, SSRF, SSTI, file-upload and JS-rendered (SPA) content are still not covered.
- **Privilege escalation is enumerated, not executed.** `local_privesc_check` lists SUID/sudo/kernel/capability candidates; actually exploiting them still needs a specific `local_exploit` module and session.
- **`credential_validation` covers SMB/LDAP/WinRM/SSH/MSSQL/FTP/MySQL** via netexec/curl/mysql; other protocols (PostgreSQL, Oracle, …) are not implemented.
- **Objectives `ad`/`credentials`/`custom` do not filter the planner yet** — only `web` narrows the proposal set; the rest behave like `full`.
- **No automatic retry** of failed intents yet: `OffensiveStore.requeue_failed` exists but the runner does not drive it.
- **The finding-verification gate is heuristic.** Confirmed graph assets (valid credentials, footholds, recovered hashes, confirmed injections, anonymous access) are promoted to the shared `findings` table with a `confirmed_observation` classification; nuclei matches without a CVE become `unverified_hypothesis`. The mapping is hand-written (`aiszx/offensive/findings.py`) — a promotion rule, not an independent re-test.
- **The LLM is optional, additive and constrained.** With `offensive.llm.enabled`, a model may *suggest* intents (proposer); with `offensive.llm.approval_enabled`, it may also *approve* intents at/below `approval_risk_ceiling` (approver). Both are additive: the deterministic planner still runs, intrusive/destructive still require a human, and every suggestion/decision passes the validator and scope gate. The model cannot execute or bypass scope, the blocked-type list or the risk policy.
- **Intents execute up to `offensive.budget.max_concurrent_workers` at once**, but the tool execution stays off the database; results are recorded by a single writer.
- **`exploit_run` and `lateral_exec` are disabled by default** and always approval-gated; `persistence` is not implemented and is blocked.
- **Declarative web-attack knowledge pack.** `config/techniques.yaml` ships 17 techniques (NoSQLi, LFI, XXE in-band/OOB, PHP filter chains, path traversal, log/mail poisoning, phar deserialisation, type juggling, JWT `alg:none`, prototype pollution, blind XSS, host-header poisoning, rate-limit bypass, `.git` exposure). `xxe_test` is the only new intent with a wired adapter (in-band markers + out-of-band callback); the other entries are knowledge-only until their adapters/intents land. See `docs/knowledge/attack-paths.md`.
- **The AD credential-graph curriculum is not implemented.** ACL/DACL abuse, ADCS (ESC1/8/15/16), Kerberos delegation/RBCD/S4U, gMSA/LAPS, cross-domain trusts and relay are deferred pending a written safety design (`docs/ARCHITECTURE.md` §20.2). Forward-looking assessment rules (`ADCS-001`, `SMB-007`, `KERB-001`, `HTTP-009`, `JWT-001`) are in place and fire once their producers land.
