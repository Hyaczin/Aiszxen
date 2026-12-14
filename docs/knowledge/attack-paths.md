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
| `lfi_file_read`, `php_filter_chain`, `path_traversal_file_read` | `lfi_test` | `lfi_test` | Era, Instant, Trick |
| `log_poisoning_lfi` | `lfi_test` | `lfi_test` | Reset |
| `mail_poisoning_lfi` | `lfi_test` | knowledge only | Trick, Reset |
| `xxe_inband`, `xxe_oob` | `xxe_test` | `xxe_test` | Pollution, Snoopy |
| `phar_deserialization`, `prototype_pollution_node` | `deserialization_test` | `deserialization_test` | Broscience, Pollution |
| `type_juggling_bypass` | `sqli_test` | `sqli_test` | Altered |
| `jwt_none_alg` | `jwt_test` | `jwt_test` | Instant |
| `blind_xss_oob` | `xss_test` | `xss_test` | Imagery |
| `reset_host_poisoning` | `ssrf_test` | `ssrf_test` | — |
| `rate_limit_header_bypass` | `bruteforce` | knowledge only | Altered |
| `git_dir_exposure` | `content_discovery` | `content_discovery` | Editorial |

Notes:

- "knowledge only" means the entry ships declarative payload/marker knowledge, but no adapter
  consumes it yet. Today only `mail_poisoning_lfi` (needs a mail-sending application flow) and
  `rate_limit_header_bypass` (an evasion technique that contradicts the brute-force safety
  posture) remain knowledge-only.
- `log_poisoning_lfi` / `mail_poisoning_lfi` ship a benign PHP marker (`AISZX_*_MARKER`) rather
  than an RCE one-liner. The marker confirms the inject-and-include chain without shipping a
  webshell (which host antivirus quarantines, and which the non-destructive design prefers to
  keep as a later, gated step).
- `{CALLBACK}` in a payload is a placeholder the consuming adapter replaces with an out-of-band
  callback URL (see `aiszx/offensive/oob.py`).

## 3. AD credential-graph curriculum → foundation shipped, adapters deferred

The CPTS AD boxes teach ACL/DACL abuse, certificate templates (ADCS ESC1/8/15/16), Kerberos
delegation/RBCD/S4U, gMSA/LAPS, cross-domain trusts and relay. A written safety design exists
(`docs/knowledge/ad-safety-design.md`), and the foundation is shipped: the domain-level data model
(migration 0014), the identity inventory (username-format generation + CSV import), the `ad` CLI and
`bloodhound-python`/`bloodyAD`/`certipy` tool registration. The live enumeration adapters that populate
the domain model from a real directory, and the abusive techniques (ACL/DACL abuse, ADCS, delegation
abuse, gMSA/LAPS password retrieval, cross-domain relay) remain deferred per that design. These
assessment rules are in place (forward-looking: each fires once its producer lands):

| Rule | Observation key (future module/intent) | Boxes |
|---|---|---|
| `ADCS-001` | `adcs.vulnerable_template` (`ldap.adcs`) | Authority, Fluffy, TombWatcher |
| `SMB-007` | `smb.secret_files` (`smb.share_triage`) | Administrator, POV, Voleur |
| `KERB-001` | `kerberos.posture` (`kerberos.posture`) | Voleur, Authority |
| `HTTP-009` | `http.git_exposed` (`http.git_exposure`) | Editorial, Ghost |
| `JWT-001` | `jwt.alg_none` (`jwt_test`) | Instant |

## 4. Coverage status

- **Covered now:** SQLi (incl. type juggling), LFI (incl. PHP filter chains, path traversal and
  log poisoning), SSRF (incl. host-header poisoning), SSTI, command injection, XSS (incl. blind
  XSS callback), XXE, JWT `alg:none`, prototype pollution, phar deserialisation, `.git`
  exposure, upload abuse, vhost/DNS chaining, r-services, Kerberoast / pass-the-hash / DCSync
  (off by default), AD credential-graph posture (`ad_recon`: delegation + gMSA),
  privilege-escalation enumeration (reported as findings), anonymous service discovery, exploit
  lookup (3 mapped CVEs).
- **Partial:** hash cracking (in-process md5/sha1 only), SQLi depth (no file-read/os-shell path),
  AD attacks (ACL/DACL, ADCS, delegation abuse, relay and gMSA/LAPS password retrieval deferred),
  privesc (enumeration only; exploitation needs `local_exploit`), credential-material triage,
  phar deserialisation (requires a reachable gadget chain; rarely detected generically).
- **Knowledge-only:** `mail_poisoning_lfi` (needs a mail-sending application flow) and
  `rate_limit_header_bypass` (an evasion technique intentionally not automated).
