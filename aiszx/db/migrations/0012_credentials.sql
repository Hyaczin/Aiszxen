-- Milestone 18: operator-supplied credentials for authenticated scanning.
CREATE TABLE offensive_credentials (
    id         TEXT PRIMARY KEY,
    target_id  TEXT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    protocol   TEXT NOT NULL,
    username   TEXT NOT NULL,
    password   TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (target_id, protocol, username)
);
