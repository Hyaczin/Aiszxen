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
