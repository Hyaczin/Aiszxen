# Active Directory credential-graph — safety design

This is the written safety design that gates the authenticated AD attack surface. The AD
credential-graph curriculum (ACL/DACL abuse, ADCS, Kerberos delegation/RBCD/S4U, gMSA/LAPS,
cross-domain trusts and relay) is high-impact and cross-host, so each technique is introduced
**only** as a bounded, read-only, scope- and approval-gated step — never as a one-shot "domain
admin" chain.

## 1. Principles

1. **Read-only first.** Every step must only *read* directory/service state the authenticated
   account is already permitted to see. No directory writes, no object modification, no
   credential *modification*.
2. **Credentials are a prerequisite, never a product.** AD intents run with operator-supplied or
   already-validated credentials. The tool never guesses accounts, never sprays, and never holds
   a credential unless the operator supplied or confirmed it.
3. **Scope gate, twice.** Targets are re-checked against the engagement scope in the validator
   and again by the process scope guard immediately before execution.
4. **Approval and config gates.** Read-only enumeration is `active_noisy` (approval per the task
   mode). Secret *disclosure* (Kerberoasting, DCSync, LAPS/gMSA password read) and any lateral
   execution stay `intrusive`, default **disabled**, and always require a human decision.
5. **No destructive actions.** Persistence, domain-object deletion and password reset are blocked
   and out of scope.

## 2. Gating model

| Capability | Risk | Config gate (default) | Approval |
|---|---|---|---|
| `ad_recon` (delegation + gMSA posture) | `active_noisy` | — | per task mode |
| `kerberoast` (request TGS hashes) | `intrusive` | `allow_kerberoasting` = **false** | always |
| `dcsync` (replicate DC credentials) | `intrusive` | `allow_dcsync` = **false** | always |
| `pass_the_hash` (lateral move) | `intrusive` | `allow_pass_the_hash` = **false** | always |
| `lateral_exec` / `mimikatz_dump` | `intrusive` | `allow_post_exploitation` = **false** | always |
| `gmsa_read` / `laps_read` (read gMSA/LAPS passwords) | `intrusive` | `allow_laps_gmsa_read` = **false** | always |
| `adcs_enrol` (request a certificate) | `intrusive` | `allow_adcs_enrolment` = **false** | always |

## 3. Implemented now

- **`ad_recon`** — a single, read-only, bounded `netexec ldap` intent that enumerates
  **Kerberos delegation** (`--trusted-for-delegation`) and **gMSA accounts** (`--gmsa`), and
  promotes `unconstrained_delegation`, `constrained_delegation` and `gmsa_account` observations
  to reportable findings (`OFF-AD-001`). It runs no secret dump and modifies nothing.

## 4. Implemented with per-technique bounds (secret disclosure + bounded enrolment)

The **read-only disclosure** and **bounded-enrolment** techniques are now wired, each as a single,
operator-supplied-credential, approval-gated step:

- **`gmsa_read`** — `netexec ldap --gmsa`. Reads gMSA managed passwords the authenticated account is
  already permitted to read. Secret disclosure: `allow_laps_gmsa_read` = **false**, `intrusive`,
  always approval-gated, reported as **CONFIRMED** recovered credential material (never automatic).
- **`laps_read`** — `netexec ldap --laps`. Reads LAPS passwords the account may read. Same gate and
  confidence as `gmsa_read`.
- **`adcs_enrol`** — `certipy req` against an **operator-specified** CA + template + target UPN, run
  only after read-only `certipy find` enumeration (`ad inventory --certipy`) has identified a
  vulnerable template. Enrolment stays behind `allow_adcs_enrolment` = **false** and always requires
  the operator to authorise the specific request; it never enrols on its own.

## 5. Still blocked (destructive / forging)

These modify the directory, forge credentials, or relay authentication, so they violate Principles 1
and 5 and remain **not implemented** until an explicit per-technique design lands:

- **ACL/DACL *abuse*** (`GenericAll`/`WriteDacl`/`WriteOwner` *writes*). ACL **collection** is done
  (read-only, `ad inventory --bloodhound` records `acl_*` relationships); the *abusive write* is
  blocked.
- **Kerberos delegation abuse (RBCD/S4U write + constrained impersonation)** — requires writing
  `msDS-AllowedToActOnBehalfOfOtherIdentity` and forging service tickets; blocked.
- **Cross-domain/forest trust *impersonation*** — trust **enumeration** ships (read-only); SID-history
  / inter-realm TGT forgery across a trust is deferred.
- **NTLM/Kerberos relay** — requires an explicit `allow_relay` design and is currently blocked.

## 6. Evidence and reporting

Every AD step writes its raw output as evidence (hashed, in the run directory) and promotes only
*confirmed* assets to the shared `findings` table via `aiszx/offensive/findings.py`. Posture
observations are reported at `POTENTIAL` confidence (observed, not yet exploited); credential/hash
disclosure is reported at `CONFIRMED`.
