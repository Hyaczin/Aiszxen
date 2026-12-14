"""Persistence for the AD assessment subsystem (domain-level data model).

``AdStore`` writes and reads the ``ad_*`` / ``identity_candidates`` tables added by migration
0014. It is deliberately plain: the heavy lifting (read-only LDAP/BloodHound/bloodyAD/Certipy
enumeration) happens in the inventory adapters that populate it; this module only stores and
queries the domain context.
"""

from __future__ import annotations

from typing import Any

from aiszx.ad import identity
from aiszx.core.ids import new_id
from aiszx.core.timeutil import iso

OBJECT_KINDS = ("user", "group", "computer", "other")


class AdStore:
    def __init__(self, db: Any) -> None:
        self.db = db

    # -- domains -------------------------------------------------------------
    def upsert_domain(self, engagement_id: str, dns_domain: str, *, netbios_name: str | None = None,
                      domain_sid: str | None = None, source: str = "manual") -> str:
        dns = (dns_domain or "").strip().lower()
        if not dns:
            raise ValueError("a DNS domain is required")
        now = iso()
        row = self.db.query_one("SELECT id FROM ad_domains WHERE engagement_id = ? AND dns_domain = ?",
                                (engagement_id, dns))
        if row:
            self.db.execute(
                "UPDATE ad_domains SET netbios_name = COALESCE(?, netbios_name), "
                "domain_sid = COALESCE(?, domain_sid), source = ?, last_seen = ? WHERE id = ?",
                (netbios_name, domain_sid, source, now, row["id"]))
            return row["id"]
        did = new_id()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO ad_domains (id, engagement_id, dns_domain, netbios_name, domain_sid, "
                "source, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (did, engagement_id, dns, netbios_name, domain_sid, source, now, now))
        return did

    def domains(self, engagement_id: str) -> list[dict]:
        rows = self.db.query("SELECT * FROM ad_domains WHERE engagement_id = ? ORDER BY dns_domain",
                             (engagement_id,))
        return [dict(r) for r in rows]

    def get_domain(self, engagement_id: str, dns_domain: str) -> dict | None:
        row = self.db.query_one("SELECT * FROM ad_domains WHERE engagement_id = ? AND dns_domain = ?",
                                (engagement_id, (dns_domain or "").strip().lower()))
        return dict(row) if row else None

    # -- directory objects ---------------------------------------------------
    def record_object(self, domain_id: str, kind: str, name: str, *, sam_account: str | None = None,
                      upn: str | None = None, sid: str | None = None, description: str | None = None,
                      source: str = "manual") -> None:
        if kind not in OBJECT_KINDS:
            raise ValueError(f"kind must be one of {OBJECT_KINDS!r}")
        name = (name or "").strip()
        if not name:
            raise ValueError("an object name is required")
        row = self.db.query_one("SELECT id FROM ad_objects WHERE domain_id = ? AND kind = ? AND name = ?",
                                (domain_id, kind, name))
        if row:
            self.db.execute(
                "UPDATE ad_objects SET sam_account = COALESCE(?, sam_account), upn = COALESCE(?, upn), "
                "sid = COALESCE(?, sid), description = COALESCE(?, description), source = ? WHERE id = ?",
                (sam_account, upn, sid, description, source, row["id"]))
            return
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO ad_objects (id, domain_id, kind, name, sam_account, upn, sid, description, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_id(), domain_id, kind, name, sam_account, upn, sid, description, source))

    def objects(self, domain_id: str, kind: str | None = None) -> list[dict]:
        sql = "SELECT * FROM ad_objects WHERE domain_id = ?"
        params: list[Any] = [domain_id]
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        sql += " ORDER BY kind, name"
        return [dict(r) for r in self.db.query(sql, params)]

    # -- relationships -------------------------------------------------------
    def record_relationship(self, domain_id: str, subject: str, relation: str, object_: str,
                            *, source: str = "manual") -> None:
        with self.db.transaction():
            self.db.execute(
                "INSERT OR IGNORE INTO ad_relationships (id, domain_id, subject, relation, object, source) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (new_id(), domain_id, subject, relation, object_, source))

    def relationships(self, domain_id: str) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM ad_relationships WHERE domain_id = ? ORDER BY relation, subject, object",
            (domain_id,))]

    # -- owned principals (attack-path seeds) ---------------------------------
    def add_owned(self, domain_id: str, name: str, *, source: str = "manual") -> bool:
        name = (name or "").strip()
        if not name:
            return False
        row = self.db.query_one("SELECT id FROM ad_owned WHERE domain_id = ? AND name = ?",
                                (domain_id, name))
        if row:
            return False
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO ad_owned (id, domain_id, name, source, created_at) VALUES (?, ?, ?, ?, ?)",
                (new_id(), domain_id, name, source, iso()))
        return True

    def owned(self, domain_id: str) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM ad_owned WHERE domain_id = ? ORDER BY name", (domain_id,))]

    def remove_owned(self, domain_id: str, name: str) -> bool:
        with self.db.transaction():
            cur = self.db.execute("DELETE FROM ad_owned WHERE domain_id = ? AND name = ?",
                                  (domain_id, name))
            return cur.rowcount > 0

    # -- coverage ------------------------------------------------------------
    def record_coverage(self, domain_id: str, check_key: str, outcome: str, *, note: str | None = None,
                        run_id: str | None = None) -> None:
        now = iso()
        row = self.db.query_one("SELECT id FROM ad_coverage WHERE domain_id = ? AND check_key = ?",
                                (domain_id, check_key))
        if row:
            self.db.execute(
                "UPDATE ad_coverage SET outcome = ?, note = ?, run_id = ?, finished_at = ? WHERE id = ?",
                (outcome, note, run_id, now, row["id"]))
            return
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO ad_coverage (id, domain_id, check_key, outcome, note, run_id, finished_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (new_id(), domain_id, check_key, outcome, note, run_id, now))

    def coverage(self, domain_id: str) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM ad_coverage WHERE domain_id = ? ORDER BY check_key", (domain_id,))]

    # -- identity candidates -------------------------------------------------
    def add_identity(self, engagement_id: str, name: str, username: str, *, upn: str | None = None,
                     source: str = "manual", provenance: str | None = None) -> bool:
        username = (username or "").strip().lower()
        name = (name or "").strip()
        if not username or not name:
            return False
        row = self.db.query_one("SELECT id FROM identity_candidates WHERE engagement_id = ? AND username = ?",
                                (engagement_id, username))
        if row:
            return False
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO identity_candidates (id, engagement_id, name, username, upn, source, provenance, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (new_id(), engagement_id, name, username, upn, source, provenance, iso()))
        return True

    def identity_candidates(self, engagement_id: str) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM identity_candidates WHERE engagement_id = ? ORDER BY username", (engagement_id,))]

    def import_identities(self, engagement_id: str, rows: list[dict], *, source: str = "csv") -> int:
        """Generate username candidates for CSV-imported names and store them. Returns the count added."""
        added = 0
        for row in rows:
            name = (row.get("name") or "").strip()
            upn = (row.get("email") or None)
            for cand in identity.candidates_for(name, upn=upn):
                if self.add_identity(engagement_id, name, cand["username"], upn=cand["upn"],
                                     source=source, provenance="username-format"):
                    added += 1
        return added

    # -- summary -------------------------------------------------------------
    def status(self, engagement_id: str) -> dict:
        domains = self.domains(engagement_id)
        counts = {k: 0 for k in OBJECT_KINDS}
        for d in domains:
            for obj in self.objects(d["id"]):
                counts[obj["kind"]] += 1
        return {
            "domains": len(domains),
            "objects_by_kind": counts,
            "identities": len(self.identity_candidates(engagement_id)),
            "coverage_checks": sum(len(self.coverage(d["id"])) for d in domains),
        }

