# Attack-path knowledge map

This document maps the distilled HTB writeup corpus reviewed for capability planning
(24 boxes: 10 CWES, 15 CPTS) onto Aiszxen's concrete capabilities. It records *where* each
technique lives today — a `config/techniques.yaml` entry, an intent/adapter, a module or an
assessment rule — so a future contribution can be placed without re-deriving the mapping.

The writeup text itself is copyrighted and is **not** stored anywhere in this repository. Only
distilled payload/marker knowledge and our own attack-path descriptions are kept here.

## 1. Corpus shape

| Corpus | Boxes | Focus | What it teaches |
|---|---|---|---|
| CWES | 10 | Web application exploitation only | Exact choke points: payload- and detection-level web-attack techniques |
| CPTS | 15 | Full-path engagement (AD / Windows / Linux / pivoting / reporting) | Methodology, evidence and the AD credential graph |

## 2. Web payload pack → `config/techniques.yaml` + adapters

Declarative technique entries (`intent`, `payloads`, `markers`, `error_markers`) ship in
`config/techniques.yaml` and are consumed by adapters in `aiszx/offensive/tools/adapters.py`.

| Technique (YAML entry) | Intent | Adapter | Taught by (box) |
|---|---|---|---|
| `nosqli_auth_bypass`, `nosqli_data_dump` | `nosqli_test` | `nosqli_test` | — |
| `lfi_file_read` | `lfi_test` | `lfi_test` | — |
| `xxe_inband`, `xxe_oob` | `xxe_test` | `xxe_test` | Pollution, Snoopy |
| `php_filter_chain` | `lfi_test` | knowledge only | Era |
| `path_traversal_file_read` | `lfi_test` | knowledge only | Instant, Trick |
| `log_poisoning_lfi` | `lfi_test` | knowledge only | Reset |
| `mail_poisoning_lfi` | `lfi_test` | knowledge only | Trick, Reset |
| `phar_deserialization` | `deserialization_test` | knowledge only | Broscience |
| `type_juggling_bypass` | `sqli_test` | knowledge only | Altered |
| `jwt_none_alg` | `jwt_test` | knowledge only | Instant |
| `prototype_pollution_node` | `deserialization_test` | knowledge only | Pollution |
| `blind_xss_oob` | `xss_test` | knowledge only | Imagery |
| `reset_host_poisoning` | `ssrf_test` | knowledge only | — |
| `rate_limit_header_bypass` | `bruteforce` | knowledge only | Altered |
| `git_dir_exposure` | `content_discovery` | knowledge only | Editorial |

Notes:

- "knowledge only" means the entry ships declarative payload/marker knowledge, but no adapter
  consumes it yet — the intent type is planned, not wired. Only `xxe_test` has an adapter today.
- `log_poisoning_lfi` / `mail_poisoning_lfi` ship a benign PHP marker (`AISZX_*_MARKER`) rather
  than an RCE one-liner. The marker confirms the inject-and-include chain without shipping a
  webshell (which host antivirus quarantines, and which the non-destructive design prefers to
  keep as a later, gated step).
- `{CALLBACK}` in a payload is a placeholder the consuming adapter replaces with an out-of-band
  callback URL (see `aiszx/offensive/oob.py`).

## 3. AD credential-graph curriculum → deferred

The CPTS AD boxes teach ACL/DACL abuse, certificate templates (ADCS ESC1/8/15/16), Kerberos
delegation/RBCD/S4U, gMSA/LAPS, cross-domain trusts and relay. Aiszxen defers the authenticated
AD milestone pending a written safety design (see `docs/ARCHITECTURE.md` §20.2). When it lands it
will need the intents and modules from the handoff brief, plus these assessment rules already
added (forward-looking: each fires once its producer lands):

| Rule | Observation key (future module/intent) | Boxes |
|---|---|---|
| `ADCS-001` | `adcs.vulnerable_template` (`ldap.adcs`) | Authority, Fluffy, TombWatcher |
| `SMB-007` | `smb.secret_files` (`smb.share_triage`) | Administrator, POV, Voleur |
| `KERB-001` | `kerberos.posture` (`kerberos.posture`) | Voleur, Authority |
| `HTTP-009` | `http.git_exposed` (`http.git_exposure`) | Editorial, Ghost |
| `JWT-001` | `jwt.alg_none` (`jwt_test`) | Instant |

## 4. Coverage status

- **Covered now:** SQLi, LFI, SSRF, SSTI, command injection, upload abuse, vhost/DNS chaining,
  r-services, Kerberoast / pass-the-hash / DCSync (off by default), privilege-escalation
  enumeration, anonymous service discovery, exploit lookup (3 mapped CVEs).
- **Partial:** hash cracking (in-process md5/sha1 only), SQLi depth (no file-read/os-shell path),
  AD attacks (no ACL/delegation/cert/relay), web-form feeding (SQLi/CMDi/XSS only), privesc
  (enumeration only), credential-material triage.
- **Missing but now shipped as knowledge:** XXE (adapter done), PHP deserialisation/phar, PHP
  stream wrappers, log/mail poisoning, prototype pollution, blind XSS, type juggling, JWT
  `alg:none`, path traversal (distinct from LFI), `.git` recovery.
