-- Milestone 23 (AD foundation): domain-level data model, identity inventory and AD coverage.
-- The AD subsystem is engagement-scoped; records are populated by read-only inventory
-- (LDAP/BloodHound/bloodyAD/Certipy adapters) and the `ad` CLI, and consumed by AD assessment rules.

CREATE TABLE ad_domains (
    id            TEXT PRIMARY KEY,
    engagement_id TEXT NOT NULL REFERENCES engagements(id) ON DELETE CASCADE,
    dns_domain    TEXT NOT NULL,
    netbios_name  TEXT,
    domain_sid    TEXT,
    source        TEXT NOT NULL,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    UNIQUE (engagement_id, dns_domain)
);

CREATE TABLE ad_objects (
    id          TEXT PRIMARY KEY,
    domain_id   TEXT NOT NULL REFERENCES ad_domains(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('user', 'group', 'computer', 'other')),
    name        TEXT NOT NULL,
    sam_account TEXT,
    upn         TEXT,
    sid         TEXT,
    description TEXT,
    source      TEXT NOT NULL,
    UNIQUE (domain_id, kind, name)
);

CREATE TABLE ad_relationships (
    id        TEXT PRIMARY KEY,
    domain_id TEXT NOT NULL REFERENCES ad_domains(id) ON DELETE CASCADE,
    subject   TEXT NOT NULL,
    relation  TEXT NOT NULL,
    object    TEXT NOT NULL,
    source    TEXT NOT NULL,
    UNIQUE (domain_id, subject, relation, object)
);

CREATE TABLE ad_coverage (
    id          TEXT PRIMARY KEY,
    domain_id   TEXT NOT NULL REFERENCES ad_domains(id) ON DELETE CASCADE,
    check_key   TEXT NOT NULL,
    outcome     TEXT NOT NULL,
    note        TEXT,
    run_id      TEXT,
    finished_at TEXT NOT NULL,
    UNIQUE (domain_id, check_key)
);

CREATE TABLE identity_candidates (
    id            TEXT PRIMARY KEY,
    engagement_id TEXT NOT NULL REFERENCES engagements(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    username      TEXT NOT NULL,
    upn           TEXT,
    source        TEXT NOT NULL,
    provenance    TEXT,
    created_at    TEXT NOT NULL,
    UNIQUE (engagement_id, username)
);
