-- Milestone 30 (AD paths + unification): owned principals for deterministic attack-path analysis.

CREATE TABLE ad_owned (
    id         TEXT PRIMARY KEY,
    domain_id  TEXT NOT NULL REFERENCES ad_domains(id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    source     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (domain_id, name)
);
