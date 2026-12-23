<div align="center">

<img src="docs/assets/logo.svg?v=2" alt="Aiszxen" width="140">

# Aiszxen

**Survey, excavate, assay: reconnaissance, enumeration and bounded, approval-gated exploitation.**

A modular recon, enumeration and assessment framework for authorised penetration testing,<br>
HTB Academy and lab work on Parrot Security OS. Every finding comes with the evidence behind it.

[![release](https://img.shields.io/badge/release-v1.2.2-8c4f33)](https://github.com/Hyaczin/Aiszxen/releases)
[![license](https://img.shields.io/badge/license-MIT-f59e0b)](LICENSE)
[![ci](https://github.com/Hyaczin/Aiszxen/actions/workflows/ci.yml/badge.svg)](https://github.com/Hyaczin/Aiszxen/actions/workflows/ci.yml)
[![python](https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white)](docs/INSTALLATION.md#requirements)
[![platform](https://img.shields.io/badge/platform-Parrot%20OS-05a5c4?logo=linux&logoColor=white)](docs/INSTALLATION.md#requirements)

[Quick start](#quick-start) · [Features](#features) · [Install](docs/INSTALLATION.md) · [Usage guide](docs/usage/README.md) · [Configuration](docs/CONFIGURATION.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md)

</div>

---

## Quick start

```bash
git clone https://github.com/Hyaczin/Aiszxen.git && cd Aiszxen
bash install.sh                                           # project .venv + health check
python3 pentest.py init
python3 pentest.py engagement add htb-labs --name "HTB labs"
python3 pentest.py -e htb-labs target add <ip> --scope    # put exactly that address in scope
python3 pentest.py -e htb-labs full <ip>                  # recon + enumeration + assessment
python3 pentest.py -e htb-labs report <ip>                # Markdown, HTML and JSON report
```

Needs Parrot Security OS and Python 3.11+. Details: [Installation](docs/INSTALLATION.md).

On HackTheBox, where a machine's address changes each spawn, `target repin <name> <new-ip>` re-points an existing target, adds the new address to scope and — with `--hosts-section` — rewrites your `/etc/hosts` entry in place.

## What it is

Aiszxen assists a human tester. It automates the repetitive parts: target and scope bookkeeping, workspaces, reconnaissance, service enumeration, evidence handling and reporting. An optional goal-driven offensive subsystem (`offensive`) proposes bounded, validated actions — probing, enumeration, scanning and non-destructive checks — and never runs anything intrusive or destructive without your explicit approval.

The offensive planner is **deterministic, not an LLM**: hand-written, scope-gated rules that yield the same plan for the same inputs, with every command re-checked against scope immediately before it runs. An optional LLM layer may *suggest* intents, but each suggestion still passes the same typed validator and approval gate — the model cannot execute anything on its own.

## Features

- **Scope first.** Nothing is in scope until you add include rules, and exclusions always win. Every command is checked against scope right before it starts. → [Getting started](docs/usage/getting-started.md)
- **Reconnaissance.** Nmap host discovery, full TCP, top UDP and service identification, driven by profiles. Interrupted scans resume with `nmap --resume`. → [Reconnaissance](docs/usage/reconnaissance.md)
- **Web enumeration.** HTTP probe, WhatWeb, EyeWitness screenshots, content discovery, Nikto and virtual-host discovery, with host-name hints that you accept before they are used. → [Web](docs/usage/web.md)
- **Service enumeration.** SMB, DNS, MSRPC, SSH, FTP, LDAP/AD, NFS, SNMP, Redis, MongoDB, Elasticsearch and more, with no credentials and no brute force. → [Services](docs/usage/services.md)
- **Findings with evidence.** Observations become findings with severity, confidence and classification. An open port alone is never a finding. → [Findings](docs/usage/findings.md)
- **Goal-driven offensive tasks.** A bounded, approval-gated `offensive` runner that chains the full blackbox attack path: reconnaissance (full port scan + web probe with link/form discovery) → enumeration (per-service detect adapters for FTP/SMB/SNMP/SSH/LDAP/MySQL/NFS/Redis/MongoDB/SMTP/MSSQL/RDP/RPC, plus nuclei and gobuster) → vulnerability discovery (nuclei, sqlmap, commix, web-injection detectors for XSS, SSTI, LFI, SSRF and NoSQLi, plus file-upload testing) → exploitation (`rce_command`, Metasploit `check`/`run`, credential reuse) → post-exploitation (`post_recon`, Windows and Linux privilege-escalation checks, `mimikatz` credential dump, chat-service credential harvesting and offline hash cracking) → Active Directory attacks (`kerberoast`, `dcsync`, `pass_the_hash`), with an opt-in, double-confirmed hydra brute-force. Every intrusive action needs your decision, and every result lands in an exploration graph with evidence. → [Offensive](docs/usage/offensive.md)
- **Reports.** Markdown, HTML and JSON, with secrets redacted and every finding linked to its evidence files. A coverage ledger shows what was checked, including checks that found nothing, and takes your own verdicts. `report --all` writes an engagement-wide overview. `compare` shows what changed between runs. → [Reports](docs/usage/reports.md)
- **Built to survive crashes.** Checkpoints in SQLite, hashed evidence, `resume`, `doctor` health checks and backups. → [Runs and maintenance](docs/usage/runs.md)

## Documentation

| Guide | What's in it |
|-------|--------------|
| [Installation](docs/INSTALLATION.md) | requirements, `install.sh` options, VMware notes, upgrading |
| [Deployment checklist](docs/DEPLOYMENT.md) | fresh install step by step, backup and restore, offline use, troubleshooting |
| [Configuration](docs/CONFIGURATION.md) | where files and data live, overrides, key settings |
| [Usage guide](docs/usage/README.md) | every command, with examples and exit codes |
| [Offensive](docs/usage/offensive.md) | goal-driven offensive tasks: `offensive run`, approvals, status |
| [Tools](docs/TOOLS.md) | tool detection, install policy, nmap privileges |
| [Architecture](docs/ARCHITECTURE.md) | design, schema, module interface, recovery strategy |
| [Module development](docs/MODULE_DEVELOPMENT.md) | writing your own module |
| [Development](docs/DEVELOPMENT.md) | tests, project layout, differences from the specification |
| [Roadmap](docs/ROADMAP.md) · [Limitations](docs/LIMITATIONS.md) | milestones, and what Aiszxen doesn't do yet |

## Optional: HackTheBox VPN helper

[contrib/htb-start](contrib/htb-start/README.md) is an optional helper for Parrot desktops. It keeps your HackTheBox `.ovpn` files imported into NetworkManager, connects the exam, academy or labs profile, and sets `$LHOST` in your bash terminals. At login it reconnects the last profile and keeps watching the VPN folder in the background. Your settings stay in `~/.config/aiszx/htb-start.conf`, outside the repository. Aiszxen itself does not depend on it.

## License

Aiszxen is released under the [MIT License](LICENSE). Use it only against systems you are authorised to test.
