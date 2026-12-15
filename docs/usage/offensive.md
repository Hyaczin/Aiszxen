# Offensive tasks

`offensive` runs a **bounded, goal-driven offensive task** against one registered, in-scope target. It is the exception to Aiszxen's "enumerate, never exploit" default: it can run scanners, validation checks and — only with your explicit approval — exploitation checks. It is deliberately small, auditable and approval-gated, and it never runs destructive actions.

## How it works

1. You set a **goal** and an **objective**.
2. The planner reads the task's exploration graph (assets, facts, findings) and proposes a small set of **intents** for the current phase — it never invents targets or credentials.
3. Every intent passes the **validator**, which re-checks the target against the engagement scope and the risk/approval policy before it is stored.
4. Intents run through the same `ScopeGuard`/`ToolRunner` boundary as the rest of Aiszxen; intrusive actions always require your approval.
5. Results become assets, facts and evidence in the task's graph.

## Safety model

| Risk | Meaning | Automatic? |
|------|---------|------------|
| `passive` / `active_safe` | reads or benign requests (probe) | yes |
| `active_noisy` | scanners, crafted inputs (content discovery, nuclei, sqlmap) | depends on mode |
| `intrusive` | exploitation / credential use | never — always needs approval |
| `destructive` | may change data | never — blocked |

The approval policy is set by the task **mode** and `offensive.approvals.*` in configuration:

- `assisted` — every action needs your decision (default).
- `semi_auto` — auto-approves below the configured risk ceiling (intrusive/destructive still need approval).
- `auto` — auto-approves below the configured ceiling; intrusive/destructive always need approval.

## Quick start

```bash
python3 pentest.py -e htb-labs engagement update --auth-ref "HTB labs"
python3 pentest.py -e htb-labs target add <ip> --scope
python3 pentest.py -e htb-labs offensive run <ip> --goal "verify the web login" --objective web --mode assisted
```

In `assisted` mode (the default) nothing runs without your say-so. In a non-interactive terminal the intents wait for approval:

```bash
python3 pentest.py -e htb-labs offensive status OT-<id>
python3 pentest.py -e htb-labs offensive approve OT-<id> I-<id>
python3 pentest.py -e htb-labs offensive continue OT-<id>
```

## Commands

| Command | Purpose |
|---------|---------|
| `offensive run TARGET --goal "…" [--objective …] [--mode …]` | create a task and run it |
| `offensive continue TASK` | continue a task (after approving intents, or to resume) |
| `offensive status TASK [--json]` | show a task, its intents and assets |
| `offensive approve TASK INTENT` / `offensive deny TASK INTENT` | decide a pending intent |
| `offensive stop TASK` | request a stop at the next safe point |
| `offensive list [--json]` | list tasks |

**Objectives** (`--objective`): `web`, `full`, `credentials`, `ad`, `custom`. The objective narrows what the planner proposes; `full` is the default (end-to-end blackbox). `web` restricts to probing, content discovery, vulnerability scanning, SQL-injection checks and exploitation checks.

**Phases**: `recon` → `enum` → `attack` → `validation` → `post` → `reporting`. Each phase plans only from what earlier phases discovered.

**Active Directory.** With `--objective ad` (or `full`) and a validated domain account, the planner chains typical AD steps: `kerberoast` (GetUserSPNs), `dcsync` (secretsdump, for admin accounts) and, once an NTLM hash is replicated, `pass_the_hash` (netexec `-H`). These are all disabled by default and approval-gated — enable them with the `offensive.allow_kerberoasting` / `allow_pass_the_hash` / `allow_dcsync` switches. The secret-disclosure and bounded-enrolment steps — `gmsa_read` (gMSA passwords via `netexec ldap --gmsa`), `laps_read` (LAPS passwords via `netexec ldap --laps`) and `adcs_enrol` (`certipy req` against an operator-specified CA/template/UPN) — ship behind `offensive.allow_laps_gmsa_read` and `offensive.allow_adcs_enrolment` (both `false` by default) and always require approval. Destructive/forging techniques (ACL/DACL writes, RBCD/S4U, trust impersonation, relay) remain blocked; see `docs/knowledge/ad-safety-design.md`.

**Web exploitation.** With `--objective web`, the planner covers probing, content discovery, vulnerability scanning, SQL-injection (`sqli_test`) and command-injection (`cmd_injection_test`) testing, and exploitation checks. A confirmed SQLi/CMDi finding leads to `rce_command`, which runs one allow-listed read-only command (`id`) through sqlmap/commix (or a webshell) to establish a foothold — disabled by default and approval-gated via `offensive.allow_post_exploitation`.

**Reconnaissance & service enumeration.** In `recon`, the planner maps the full TCP surface with `port_scan` (nmap `-p- -sV`) and probes web roots with `http_probe`, which also extracts same-host links and `<form>`s. In `enum`, each discovered service gets a detect intent — `ftp_enum`/`smb_enum`/`snmp_enum` plus `service_enum` (nmap default scripts) and `ssh_enum`/`ldap_enum`/`mysql_enum`/`nfs_enum`/`redis_enum`/`mongodb_enum`/`smtp_enum`/`mssql_enum`/`rdp_enum`/`rpc_enum` (nmap NSE). Any form found is tested with sqlmap/commix.

**Credential harvesting and reuse.** `ftp_enum`/`smb_enum` download anonymous files, and every enumeration adapter scans output for `user=… password=…` patterns; discovered credentials become candidate assets and are validated against each open service (`credential_validation` over SMB/LDAP/WinRM/SSH/MSSQL/FTP/MySQL). A valid credential then drives `lateral_exec`/`kerberoast`/`dcsync`/`pass_the_hash`.

**Brute force (opt-in).** With `offensive.allow_bruteforce: true` and a `bruteforce_wordlist`, the planner proposes hydra `bruteforce` against open ftp/ssh/smb/mysql services for the `bruteforce_users`. It is intrusive, prints a lockout/DoS disclaimer, and asks for a second confirmation before running.

**Authenticated scanning.** Supply credentials per target with `credential add <target> <username> --protocol <smb|ssh|ftp|mysql|ldap|winrm|mssql|http>`. When recon detects an auth wall (HTTP 401/403/login, FTP anonymous denied, SMB no-null-session), the planner proposes `authenticated_scan` (HTTP basic-auth gobuster re-scan) or `credential_validation` for the matching service. Credentials are stored sensitive and never shown in listings or reports (`credential list` omits passwords).

**LLM assist (optional, additive).** With `offensive.llm.enabled`, an OpenAI-compatible model *proposes* extra intents; with `offensive.llm.approval_enabled`, the same model *approves* intents at/below `approval_risk_ceiling` (default `active_noisy`). The deterministic planner still runs first, intrusive/destructive always stay human, and every suggestion/decision passes the validator and scope gate.

**Post-exploitation.** A confirmed foothold (from `rce_command`) leads to `post_recon`, which runs a bounded batch of read-only enumeration commands (`id`, `uname`, `cat /etc/passwd`, `sudo -l`, `ip addr`, `ps aux`) through the foothold and records the results as a system asset and evidence. It is disabled by default and approval-gated via `offensive.allow_post_exploitation`.

**Privilege escalation.** `local_privesc_check` runs a read-only privesc enumeration batch (`sudo -l`, SUID binaries, file capabilities, kernel version, cron) through the foothold and records candidate escalation paths (a `privesc` asset).

**Sessions.** Set `offensive.lhost` to your tun0/eth0 address and a confirmed foothold is upgraded to a persistent Metasploit session via `reverse_shell` (msfvenom payload + `multi/handler`). Each new session is recorded (`offensive_sessions`) and fed to `post_session` (e.g. `local_exploit_suggester`) and `local_exploit` for actual escalation. Sessions are managed over msfrpcd (`offensive.msfrpc.*`) and live for the duration of the task. The msfrpcd client follows Metasploit 6.x conventions; adjust `offensive.msfrpc.user`/`password` to match your msfrpcd setup.

## Configuration

The behaviour is governed by the `offensive:` block in `config/framework.yaml` — budget, timeouts, approval policy, allowed/blocked intent types, the `allow_exploitation` / `allow_post_exploitation` switches, and the `exploit_modules` CVE→Metasploit mapping. See [Configuration](../CONFIGURATION.md#offensive).
