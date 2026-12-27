"""Intent catalog and subgoal completion rules for the LLM navigator.

The deterministic planner proposes the safe baseline; the LLM navigator composes the same intents
into a path toward the active subgoal. This module tells it what each intent *produces* (which
asset kinds it can create), so the navigator can reason about chaining (e.g. ``credential_validation``
produces a ``credential``, which then unlocks lateral movement).
"""

from __future__ import annotations

from aiszx.offensive.models import INTENT_TYPES

PRODUCES = {
    "port_scan": ["service"],
    "http_probe": ["endpoint", "parameter", "technology", "auth_required"],
    "content_discovery": ["endpoint"],
    "vuln_scan": ["vulnerability"],
    "sqli_test": ["vulnerability"],
    "sqli_dump": ["hash"],
    "cmd_injection_test": ["vulnerability"],
    "xss_test": ["vulnerability"],
    "ssti_test": ["vulnerability"],
    "lfi_test": ["vulnerability"],
    "ssrf_test": ["vulnerability"],
    "nosqli_test": ["vulnerability", "session"],
    "idor_test": ["vulnerability"],
    "xxe_test": ["vulnerability"],
    "jwt_test": ["vulnerability"],
    "deserialization_test": ["vulnerability"],
    "upload_test": ["vulnerability", "foothold"],
    "mimikatz_dump": ["hash", "credential"],
    "windows_privesc_check": ["privesc"],
    "hash_crack": ["credential"],
    "ssh_privesc_check": ["privesc"],
    "mattermost_harvest": ["credential"],
    "vhost_discovery": ["endpoint"],
    "smb_enum": ["share"],
    "nfs_enum": ["share"],
    "credential_validation": ["credential"],
    "bruteforce": ["credential"],
    "authenticated_scan": ["endpoint"],
    "web_login": ["session", "credential"],
    "exploit_check": ["fact"],
    "exploit_run": ["session"],
    "kerberoast": ["hash"],
    "ad_recon": ["ad_observation"],
    "pass_the_hash": ["session"],
    "dcsync": ["hash"],
    "gmsa_read": ["hash"],
    "laps_read": ["hash"],
    "adcs_enrol": ["hash"],
    "reverse_shell": ["session"],
    "post_session": ["session"],
    "local_exploit": ["session"],
    "custom_command": ["fact"],
    "custom_poc": ["fact"],
}


def tool_catalog() -> list[dict]:
    return [
        {
            "type": name,
            "phase": spec.phase,
            "risk": spec.risk,
            "description": spec.description,
            "produces": PRODUCES.get(name, []),
        }
        for name, spec in INTENT_TYPES.items()
    ]


def subgoal_done(subgoal_id: str, assets_by_kind: dict) -> bool:
    """Whether a subgoal's success condition is met by the assets currently on the graph.

    Conservative by design: only the conditions that are directly observable from asset kinds are
    modelled. ``escalate_privileges``/``move_laterally`` intentionally return False until a root
    signal or a session exists, so they are never marked done prematurely.
    """
    if subgoal_id in ("map_surface", "map_web_surface", "enumerate_ad"):
        return bool(assets_by_kind.get("service") or assets_by_kind.get("endpoint"))
    if subgoal_id in ("gain_foothold", "find_and_confirm_web_vulns", "validate_credentials"):
        return bool(assets_by_kind.get("session") or assets_by_kind.get("foothold")
                    or assets_by_kind.get("vulnerability")
                    or any(c.value.get("valid") for c in assets_by_kind.get("credential", [])))
    return False
