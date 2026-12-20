# Configuration

## Where things live

| What | Default location | Override |
|------|------------------|----------|
| Code | this repository | — |
| Shipped defaults | `config/*.yaml` (framework, tools, modules, profiles, service_map, reporting) | — (don't edit; override instead) |
| Your overrides | `~/.config/aiszx/framework.yaml`, `~/.config/aiszx/tools.yaml` | `--config-dir`, `$AISZX_CONFIG_DIR`, `$XDG_CONFIG_HOME` |
| Data (DB, logs, workspaces) | `~/.local/share/aiszx/` | `--data-dir`, `$AISZX_DATA_DIR`, `paths.data_dir`, `$XDG_DATA_HOME` |

Precedence, highest first: CLI flag → environment variable → user config → XDG default.

```
~/.local/share/aiszx/
├── aiszx.db                         # SQLite: engagements, scope, targets, audit trail
├── logs/aiszx.log                   # central JSON-lines log (rotated)
└── engagements/<engagement>/
    ├── engagement.yaml  scope.yaml  # human-readable mirrors of the database
    ├── runs/                        # range-level runs (later milestones)
    └── targets/<target>/
        ├── target.yaml
        ├── history/                 # compare_<time>.json
        ├── consolidated/            # report.{md,html,json}: latest view, rewritten by each `report`
        ├── runs/ logs/target.log
        └── runs/<YYYY-MM-DD_HHMMSS>/  scope/ reconnaissance/ enumeration/{http,smb,...}/
                                       evidence/{screenshots,supporting,protected}/ findings/
                                       assessment/ logs/ reports/
```

The mirrors (`*.yaml` under engagements) are regenerated from the database. Edits to them are not read back. Use the CLI, or `scope import` for scope files.

## Configuration

See what's in effect, and check that it's valid:

```bash
python3 pentest.py config show
```

Override only what you need. Copy [config/templates/framework.user.example.yaml](../config/templates/framework.user.example.yaml) to `~/.config/aiszx/framework.yaml`. Mappings merge and lists replace. Unknown keys and wrong types are errors, so typos don't fail silently.

Key settings:

| Key | Default | Meaning |
|-----|---------|---------|
| `engagements.default_slug` | `default` | engagement used when `-e` is not given |
| `scope.resolve_hostnames` | `true` | resolve hostname targets at registration (system resolver, honours `/etc/hosts`) |
| `scope.strict_hostname_resolution` | `true` | a hostname is in scope only if **every** resolved address is covered by an IP/CIDR include rule |
| `workspace.*` | see file | directory layout and permissions (`evidence/protected` is `0700`) |
| `logging.*` | INFO to file, WARNING to console | `-v`, `-vv` and `-q` adjust the console |

## Offensive

The goal-driven offensive subsystem is configured under the `offensive:` key in [config/framework.yaml](../config/framework.yaml). Key switches:

| Key | Default | Meaning |
|-----|---------|---------|
| `offensive.enabled` | `true` | master switch |
| `offensive.require_authorisation_ref` | `true` | refuse to start a task unless the engagement has an authorisation reference |
| `offensive.allow_exploitation` | `false` | allow `msfconsole run` (always intrusive and approval-gated) |
| `offensive.allow_post_exploitation` | `false` | allow command execution with validated credentials |
| `offensive.allow_kerberoasting` | `false` | allow `GetUserSPNs` (Kerberoasting) |
| `offensive.allow_pass_the_hash` | `false` | allow `netexec -H` (lateral movement with an NTLM hash) |
| `offensive.allow_dcsync` | `false` | allow `secretsdump -just-dc` (DCSync) |
| `offensive.allow_bruteforce` | `false` | allow hydra wordlist brute force (intrusive; disclaimer + double-confirm) |
| `offensive.bruteforce_wordlist` | `null` | password list for `bruteforce` (required when `allow_bruteforce` is true) |
| `offensive.bruteforce_users` | `admin, administrator, root, guest, user, test` | usernames to try in `bruteforce` |
| `offensive.allow_custom_commands` | `false` | allow the novel `custom_command` intent (sandbox-only) |
| `offensive.sandbox.enabled` | `false` | allow novel/LLM-supplied commands to run in an ephemeral sandbox |
| `offensive.sandbox.image` / `proxy` | see file | sandbox container image / recording MITM proxy address |
| `offensive.approvals.assisted` | `all` | approval policy for `--mode assisted` |
| `offensive.approvals.semi_auto_risks` | `intrusive, destructive` | risks that still need approval in semi-auto |
| `offensive.approvals.auto_risks` | *(empty)* | risks that need approval in auto (intrusive/destructive always do) |
| `offensive.budget.*` | see file | max intents, per-type, durations, workers, attempts |
| `offensive.allowed_intent_types` / `blocked_intent_types` | see file | which intent types may run (`persistence` is blocked) |
| `offensive.exploit_modules` | CVE→module map | which Metasploit modules the planner may propose |
| `offensive.lhost` / `offensive.lport` | `null` / `4444` | reverse-shell listener address/port (`lhost` must be set to enable `reverse_shell`) |
| `offensive.msfrpc.*` | `127.0.0.1:55553` | msfrpcd address, user and password for persistent sessions |
| `offensive.llm.enabled` / `model` / `base_url` | see file | optional LLM intent proposer (any OpenAI-compatible endpoint) |
| `offensive.llm.approval_enabled` | `false` | let the LLM approve intents at/below `approval_risk_ceiling` (intrusive/destructive always stay human) |
| `offensive.llm.approval_risk_ceiling` | `active_noisy` | highest risk the LLM approver may decide (`passive` / `active_safe` / `active_noisy`) |

