"""Finding proof lifecycle: the three terminal states of evidence quality.

A finding is ``confirmed`` (independently re-verified), ``ruled_out`` (re-verification failed) or
``open_proof_gap`` (evidence insufficient to report as a confirmed vulnerability). This is the
"prove it" gate borrowed from Strix's finding lifecycle: an eager LLM may *propose* many findings,
but only a directly observed fact may read as a confirmed vulnerability.

The existing five analysis classifications map onto these three states. ``open_proof_gap`` is a
*derived* state, not a new ``findings.classification`` value, so it needs no schema migration and
never changes what the report pipeline stores.
"""

from __future__ import annotations

from aiszx.assessment.model import CONFIRMED, FALSE_POSITIVE, HYPOTHESIS, MANUAL, POTENTIAL

PROOF_CONFIRMED = "confirmed"
PROOF_RULED_OUT = "ruled_out"
PROOF_OPEN = "open_proof_gap"

PROOF_STATES = (PROOF_CONFIRMED, PROOF_RULED_OUT, PROOF_OPEN)

PROOF_LABELS = {
    PROOF_CONFIRMED: "independently re-verified",
    PROOF_RULED_OUT: "re-verification failed",
    PROOF_OPEN: "evidence insufficient to report as a confirmed vulnerability",
}

# Only a directly-observed fact is "confirmed". Everything else is an open proof gap until an
# independent re-verification closes it one way or the other.
_CONFIRMED = {CONFIRMED}
_RULED_OUT = {FALSE_POSITIVE}


def proof_state(classification: str) -> str:
    """Map an analysis classification to its three-state proof lifecycle."""
    if classification in _CONFIRMED:
        return PROOF_CONFIRMED
    if classification in _RULED_OUT:
        return PROOF_RULED_OUT
    if classification in (POTENTIAL, MANUAL, HYPOTHESIS):
        return PROOF_OPEN
    return PROOF_OPEN


def is_reportable(classification: str) -> bool:
    """Whether a finding may be reported as a *confirmed* vulnerability.

    Strict by design: only ``confirmed_observation`` is reportable as confirmed. Hypotheses,
    potential configurations and manual-validation findings are recorded but withheld until a
    "prove it" pass closes the gap — this is what stops unverified LLM claims polluting reports.
    """
    return proof_state(classification) == PROOF_CONFIRMED


#: Intent types whose outcome can be independently re-verified by re-running a clean PoC. These
#: are the bounded, non-intrusive checks (injection tests, credential validation, scanning); the
#: intrusive exploitation and post-exploitation intents are deliberately not re-runnable without a
#: fresh human decision.
REVERIFIABLE_INTENTS = (
    "sqli_test", "cmd_injection_test", "xss_test", "ssti_test", "lfi_test",
    "ssrf_test", "nosqli_test", "idor_test", "xxe_test", "jwt_test",
    "deserialization_test", "upload_test", "vuln_scan", "content_discovery",
    "credential_validation", "authenticated_scan", "web_login",
)


def is_reverifiable(intent_type: str) -> bool:
    """Whether a finding produced by this intent type can be independently re-verified."""
    return intent_type in REVERIFIABLE_INTENTS


def reverify(classification: str, *, re_confirmed: bool | None) -> str:
    """Return the classification after an independent re-verification ("prove it") pass.

    ``re_confirmed=True`` closes the proof gap as a confirmed observation; ``False`` rules the
    finding out as a false positive; ``None`` means the re-run was inconclusive and the finding
    stays open.
    """
    from aiszx.assessment.model import CONFIRMED, FALSE_POSITIVE

    if re_confirmed is True:
        return CONFIRMED
    if re_confirmed is False:
        return FALSE_POSITIVE
    return classification
