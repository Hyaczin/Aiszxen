# Active Directory assessment (`ad`)

The AD subsystem adds a **domain-level data model** on top of the existing target model. It is
engagement-scoped and read-only by design: the `ad` CLI records what the LDAP / BloodHound /
bloodyAD / Certipy inventory adapters discover, derives deterministic findings and attack paths,
and generates username candidates from OSINT names.

## Commands

```bash
python3 pentest.py -e lab ad status                       # domains, object counts, identities, coverage
python3 pentest.py -e lab ad domains                      # list discovered AD domains
python3 pentest.py -e lab ad users                        # directory users (across domains)
python3 pentest.py -e lab ad groups                       # directory groups
python3 pentest.py -e lab ad computers                    # directory computers
python3 pentest.py -e lab ad coverage                     # AD coverage ledger
python3 pentest.py -e lab ad inventory <dc>               # read-only LDAP enumeration into the domain model
python3 pentest.py -e lab ad report                       # domain-level AD report (Markdown, incl. findings/paths)
python3 pentest.py -e lab ad identities import names.csv  # generate username candidates from names
python3 pentest.py -e lab ad identities list              # list identity candidates
python3 pentest.py -e lab ad owned add 'SVC@LAB.LOCAL'    # mark a principal as owned (attack-path seed)
python3 pentest.py -e lab ad owned list                   # list owned principals
python3 pentest.py -e lab ad owned sync                   # import owned principals from offensive confirmed creds/hashes
python3 pentest.py -e lab ad paths                        # BFS attack paths from owned to high-value nodes
python3 pentest.py -e lab ad followups                    # map observed AD edges to gated follow-up intents
```

All of them accept `--json` for machine-readable output.

## Identity import

`ad identities import` reads a CSV with a `name` column (full display name) or `first`/`last`
columns, plus an optional `email`/`mail` column used as the UPN. For each name it generates the
common organisational username formats deterministically — for "John Smith":

```
john.smith  jsmith  johnsmith  john_smith  smith.john  johns  smithj  john
```

Generated candidates are deduplicated across the engagement (uniqueness on `username`).

## Data model

Migration 0014 adds engagement-scoped tables: `ad_domains`, `ad_objects` (users/groups/computers),
`ad_relationships` (memberships/trusts/delegation/ACLs), `ad_coverage` (a domain-wide check ledger),
and `identity_candidates`. Migration 0015 adds `ad_owned` (principals the operator controls, used as
attack-path seeds).

## Inventory

`ad inventory <dc>` runs read-only `ldapsearch` against a domain controller — anonymous by default,
or with `--username`/`--password` — to discover the domain (RootDSE) and enumerate users, groups and
computers, then populates the domain model and coverage ledger. With credentials, add
`--bloodhound` (headless BloodHound.py collection: objects + group memberships + trusts + Kerberos
delegation + ACLs/DACLs + GPO links + OU/container hierarchy), `--certipy` (`certipy find` ADCS
assessment) and/or `--bloodyad` (`bloodyAD get trusts` read-only inspection) to record relationships
and ADCS findings:

```bash
python3 pentest.py -e lab ad inventory 10.10.10.5 \
    --domain lab.local --username svc --password 'Passw0rd!' \
    --bloodhound --certipy --bloodyad
```

`ad report` renders the stored model as a Markdown domain report.

## Findings and attack paths

`ad report` (and `ad paths` / `ad followups`) consume the collected relationship graph
deterministically — no LLM involved in graph traversal, parsing or rule firing:

- **Findings** — `ad report` emits rule-driven findings from the graph: `AD-010` (unconstrained
  delegation), `AD-011`/`AD-012` (constrained / resource-based delegation), `AD-013` (DCSync
  right-holders), `AD-014` (dangerous object-control ACLs), `AD-015` (domain trusts) and
  `ADCS-001` (ADCS ESC templates).
- **Attack paths** — `ad paths` runs BFS from `ad owned` principals (membership + ACL edges) to
  high-value targets (privileged groups, DCSync right-holders, unconstrained-delegation accounts).
  `ad owned sync` seeds the owned set from the offensive subsystem's confirmed credential/hash assets.
- **Follow-ups** — `ad followups` maps observed edges to the gated intent each enables (e.g.
  `acl_getchanges` → `dcsync` behind `allow_dcsync`; `adcs_vulnerable` → `adcs_enrol` behind
  `allow_adcs_enrolment`) and notes which edges have no adapter yet (blocked by the AD safety design).


