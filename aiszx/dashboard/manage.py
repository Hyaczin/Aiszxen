"""Write/management operations for the dashboard — CLI/GUI parity, phase 1 (engagements, targets, scope).

Every method calls the SAME store/manager the CLI commands call (EngagementStore, TargetManager,
ScopeStore), so the dashboard and the terminal behave identically and share one validation and safety
path — scope checks, archived-engagement refusal, authorisation handling, slug normalisation. This layer
adds no rules of its own; it only turns a JSON request into that call and the result into JSON.

Engine validation errors (duplicate slug, out-of-scope, archived, bad target) surface as LiveConflict
(HTTP 409) with the engine's own message. Writes run under the server's shared DB lock, like the reads.
"""

from __future__ import annotations

import ipaddress
import threading
from typing import Any

from aiszx.app import AppContext
from aiszx.assessment.model import CLASSIFICATIONS
from aiszx.core.audit import record_event
from aiszx.core.errors import AiszxError, NotFoundError
from aiszx.core.timeutil import iso
from aiszx.dashboard.live import LiveConflict, LiveNotFound
from aiszx.targets.scope import EXCLUDE, INCLUDE
from aiszx.targets.identity import normalise_target


class ManageService:
    def __init__(self, app: AppContext, *, lock: "threading.Lock | None" = None) -> None:
        self.app = app
        self._lock = lock or threading.Lock()

    # -- helpers ------------------------------------------------------------
    def _eng(self, slug: str | None):
        """Resolve an engagement by slug. Unknown slug -> 404 (not 500); blank -> 409."""
        if not slug:
            raise LiveConflict("an engagement slug is required")
        try:
            return self.app.engagements().get(slug)
        except NotFoundError as exc:
            raise LiveNotFound(str(exc)) from exc

    # -- engagements --------------------------------------------------------
    def create_engagement(self, body: dict[str, Any]) -> dict[str, Any]:
        slug = str(body.get("slug") or "").strip()
        if not slug:
            raise LiveConflict("slug is required")
        with self._lock:
            try:
                eng = self.app.engagements().create(
                    slug, name=_s(body, "name"), description=_s(body, "description"),
                    authorisation_ref=_s(body, "authorisation_ref"),
                    valid_from=_s(body, "valid_from"), valid_until=_s(body, "valid_until"))
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            return {"slug": eng.slug, "name": eng.name, "authorisation_ref": eng.authorisation_ref,
                    "validity": eng.validity(), "created": True}

    def update_engagement(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        # To BLANK a field, name it in `clear` (an empty string in the field itself is treated as
        # "absent / leave unchanged", so "" can never silently no-op). The engine's own `clear` covers
        # dates and the safety ceiling; authorisation_ref/description are blanked by sending "".
        requested_clear = set(body.get("clear") or [])
        engine_clear = tuple(c for c in requested_clear if c in ("valid_from", "valid_until", "max_safety"))
        auth = "" if "authorisation_ref" in requested_clear else _s(body, "authorisation_ref")
        desc = "" if "description" in requested_clear else _s(body, "description")
        with self._lock:
            self._eng(slug)  # unknown slug -> 404 before we attempt the write
            try:
                eng = self.app.engagements().update(
                    slug, name=_s(body, "name"), description=desc,
                    authorisation_ref=auth,
                    valid_from=_s(body, "valid_from"), valid_until=_s(body, "valid_until"),
                    max_safety=_s(body, "max_safety"), clear=engine_clear)
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            return {"slug": eng.slug, "name": eng.name, "authorisation_ref": eng.authorisation_ref,
                    "validity": eng.validity(), "max_safety": eng.roe.get("max_safety"), "updated": True}

    # -- targets ------------------------------------------------------------
    def add_target(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        raw = str(body.get("target") or "").strip()
        if not raw:
            raise LiveConflict("target is required")
        with self._lock:
            eng = self._eng(slug)
            try:
                result = self.app.targets().add(
                    eng.slug, raw, add_to_scope=bool(body.get("add_to_scope")),
                    resolve=(None if body.get("resolve") is None else bool(body.get("resolve"))),
                    notes=_s(body, "notes"))
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            t = result.target
            return {"engagement": eng.slug, "canonical": t.canonical, "kind": t.kind,
                    "in_scope": result.decision.in_scope, "added": True}

    def archive_target(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        raw = str(body.get("target") or "").strip()
        with self._lock:
            eng = self._eng(slug)
            try:
                t, changed = self.app.targets().archive(eng, raw)
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            return {"engagement": eng.slug, "canonical": t.canonical, "archived": True, "changed": changed}

    def repin_target(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        raw = str(body.get("target") or "").strip()
        ip = str(body.get("ip") or "").strip()
        if not raw or not ip:
            raise LiveConflict("target and ip are required")
        # Re-pin does NOT resolve, so the address must be a single plain IP. Reject a CIDR or hostname
        # up front — before touching scope — so a bad value can never widen the engagement's scope.
        try:
            ipaddress.ip_address(ip)
        except ValueError as exc:
            raise LiveConflict(f"'{ip}' is not a plain IP address; re-pin takes one host address") from exc
        with self._lock:
            eng = self._eng(slug)
            # The engine's repin requires the address to already be in scope, so the include rule must
            # go in first; but a failed repin must not leave the scope widened. Verify the target
            # exists first, then add the rule, then repin, and roll back a rule WE created on failure.
            try:
                self.app.targets().get(eng, raw)  # unknown target -> 409, nothing changed yet
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            added_rule = False
            try:
                outcome = self.app.scope().add(eng, ip, INCLUDE, note="re-pin via dashboard")
                added_rule = bool(getattr(outcome, "created", False))
                if added_rule:
                    self.app.scope().write_mirror(eng)
                t = self.app.targets().repin(eng, raw, ip)
                self.app.scope().write_mirror(eng)
            except AiszxError as exc:
                if added_rule:  # don't leave scope widened by a re-pin that failed afterwards
                    try:
                        self.app.scope().remove(eng, ip, INCLUDE)
                        self.app.scope().write_mirror(eng)
                    except AiszxError:
                        pass
                raise LiveConflict(str(exc)) from exc
            return {"engagement": eng.slug, "canonical": t.canonical, "address": ip, "repinned": True}

    # -- scope --------------------------------------------------------------
    def add_scope(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        value = str(body.get("value") or "").strip()
        if not value:
            raise LiveConflict("value is required")
        action = EXCLUDE if body.get("exclude") else INCLUDE
        with self._lock:
            eng = self._eng(slug)
            try:
                self.app.scope().add(eng, value, action, _s(body, "note"))
                self.app.scope().write_mirror(eng)
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            return {"engagement": eng.slug, "value": value, "action": action, "added": True}

    def remove_scope(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        value = str(body.get("value") or "").strip()
        action = EXCLUDE if body.get("exclude") else INCLUDE
        with self._lock:
            eng = self._eng(slug)
            try:
                self.app.scope().remove(eng, value, action)
                self.app.scope().write_mirror(eng)
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            return {"engagement": eng.slug, "value": value, "action": action, "removed": True}

    def check_scope(self, slug: str, value: str, *, resolve: bool = False) -> dict[str, Any]:
        """Read-only: would this host/CIDR be in scope? Mirrors `scope check` exactly."""
        with self._lock:
            eng = self._eng(slug)
            try:
                identity = normalise_target(value)
                addresses: list[str] = []
                if resolve and not identity.is_ip:
                    from aiszx.targets import resolver
                    addresses = list(resolver.resolve_host(identity.canonical))
                decision = self.app.scope().policy(eng).evaluate(identity, addresses)
            except AiszxError as exc:
                raise LiveConflict(str(exc)) from exc
            return {"engagement": eng.slug, "value": value,
                    "in_scope": decision.in_scope, "reasons": list(decision.reasons),
                    "warnings": list(decision.warnings)}

    # -- findings -----------------------------------------------------------
    def mark_finding(self, finding_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Record an analyst classification on a finding (kept across re-assessments) — mirrors
        `findings mark`. `classification` is one of CLASSIFICATIONS or "clear" to drop the override."""
        classification = str(body.get("classification") or "").strip()
        allowed = (*CLASSIFICATIONS, "clear")
        if classification not in allowed:
            raise LiveConflict(f"classification must be one of {', '.join(allowed)}")
        note = _s(body, "note")
        with self._lock:
            row = self.app.db.query_one(
                "SELECT id, target_id, classification FROM findings WHERE id = ?", (finding_id.strip(),))
            if row is None:
                raise LiveNotFound(f"finding {finding_id} not found")
            value = None if classification == "clear" else classification
            with self.app.db.transaction():
                self.app.db.execute(
                    "UPDATE findings SET analyst_classification = ?,"
                    " analyst_notes = COALESCE(?, analyst_notes), analyst_updated_at = ? WHERE id = ?",
                    (value, note, iso(), row["id"]))
                record_event(self.app.db, "finding.mark", actor=self.app.actor,
                             target_id=row["target_id"], finding=row["id"], classification=value, note=note)
            return {"finding_id": row["id"], "classification": value,
                    "effective_classification": value or row["classification"], "marked": True}


def _s(body: dict[str, Any], key: str) -> str | None:
    """A trimmed string field, or None when absent/blank — so an omitted field means 'leave unchanged'."""
    v = body.get(key)
    if v is None:
        return None
    v = str(v).strip()
    return v or None
