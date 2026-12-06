-- Milestone 11: bounded, goal-driven offensive security automation.
--
-- The offensive subsystem is deliberately separate from the reconnaissance/enumeration
-- orchestrator: an offensive task owns its own exploration graph, approval queue, action
-- budget, evidence and reports. Findings still land in the shared ``findings`` table so
-- they are visible to `findings list/show`, but ``origin`` prevents `assess` from marking
-- them "not reproduced" (assessment only reconciles findings it produced itself).

ALTER TABLE findings ADD COLUMN origin TEXT NOT NULL DEFAULT 'assessment';
ALTER TABLE findings ADD COLUMN origin_ref TEXT;

CREATE TABLE offensive_tasks (
    id                 TEXT PRIMARY KEY,                  -- OT-xxxxxxxx
    engagement_id      TEXT NOT NULL REFERENCES engagements(id) ON DELETE CASCADE,
    target_id          TEXT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    target_name        TEXT NOT NULL,                     -- canonical id, denormalised for reports
    goal               TEXT NOT NULL,
    objective          TEXT NOT NULL,                     -- tag: full | web | credentials | ad | custom
    mode               TEXT NOT NULL CHECK (mode IN ('assisted', 'semi_auto', 'auto')),
    phase              TEXT NOT NULL CHECK (phase IN ('recon', 'enum', 'attack', 'validation', 'post', 'reporting')),
    status             TEXT NOT NULL CHECK (status IN
                         ('created', 'running', 'waiting_approval', 'stopped', 'completed', 'failed', 'budget_exhausted')),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    started_at         TEXT,
    ended_at           TEXT,
    owner_pid          INTEGER,
    owner_host         TEXT,
    run_id             TEXT NOT NULL,                     -- target run directory name
    run_dir            TEXT NOT NULL,                     -- relative to the data directory
    pinned_address     TEXT,
    budget_json        TEXT NOT NULL DEFAULT '{}',
    stats_json         TEXT NOT NULL DEFAULT '{}',
    stop_requested     INTEGER NOT NULL DEFAULT 0,
    stop_reason        TEXT,
    error              TEXT
);
CREATE INDEX ix_offensive_tasks_target ON offensive_tasks (target_id, created_at);
CREATE INDEX ix_offensive_tasks_status ON offensive_tasks (status);

CREATE TABLE offensive_assets (
    id                 TEXT PRIMARY KEY,
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    kind               TEXT NOT NULL,                     -- host | address | service | endpoint | parameter |
                                                          -- technology | credential | session | share | fact
    key                TEXT NOT NULL,                     -- stable natural key, e.g. endpoint:http://host/
    value_json         TEXT NOT NULL DEFAULT '{}',
    source_intent_id   TEXT,
    confidence         TEXT NOT NULL DEFAULT 'medium' CHECK (confidence IN ('low', 'medium', 'high')),
    sensitive          INTEGER NOT NULL DEFAULT 0,
    first_seen_at      TEXT NOT NULL,
    last_seen_at       TEXT NOT NULL,
    UNIQUE (task_id, kind, key)
);
CREATE INDEX ix_offensive_assets_task ON offensive_assets (task_id, kind);

CREATE TABLE offensive_intents (
    id                 TEXT PRIMARY KEY,                  -- I-xxxxxxxxxxxx
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    type               TEXT NOT NULL,
    target             TEXT NOT NULL,                     -- URL, host or host:port; always validated
    risk               TEXT NOT NULL CHECK (risk IN ('passive', 'active_safe', 'active_noisy', 'intrusive', 'destructive')),
    phase              TEXT NOT NULL CHECK (phase IN ('recon', 'enum', 'attack', 'validation', 'post')),
    state              TEXT NOT NULL CHECK (state IN
                         ('proposed', 'pending_approval', 'approved', 'running', 'completed', 'failed',
                          'denied', 'cancelled', 'superseded')),
    payload_json       TEXT NOT NULL DEFAULT '{}',
    rationale          TEXT NOT NULL,
    confidence         TEXT NOT NULL CHECK (confidence IN ('low', 'medium', 'high')),
    source             TEXT NOT NULL CHECK (source IN ('heuristic', 'llm', 'manual')),
    source_ref         TEXT,
    requires_json      TEXT NOT NULL DEFAULT '[]',
    anchors_json       TEXT NOT NULL DEFAULT '[]',
    fingerprint        TEXT NOT NULL,
    approval_id        TEXT,
    attempts           INTEGER NOT NULL DEFAULT 0,
    lease_owner        TEXT,
    lease_expires_at   TEXT,
    result_json        TEXT NOT NULL DEFAULT '{}',
    error_class        TEXT,
    error_message      TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    started_at         TEXT,
    ended_at           TEXT,
    UNIQUE (task_id, fingerprint)
);
CREATE INDEX ix_offensive_intents_state ON offensive_intents (task_id, state, phase);
CREATE INDEX ix_offensive_intents_lease ON offensive_intents (state, lease_expires_at);

CREATE TABLE offensive_approvals (
    id                 TEXT PRIMARY KEY,
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    intent_id          TEXT NOT NULL REFERENCES offensive_intents(id) ON DELETE CASCADE,
    decision           TEXT NOT NULL CHECK (decision IN ('approved', 'denied')),
    decided_by         TEXT NOT NULL,
    decided_at         TEXT NOT NULL,
    note               TEXT
);
CREATE INDEX ix_offensive_approvals_task ON offensive_approvals (task_id, decided_at);

CREATE TABLE offensive_exploration_nodes (
    id                 TEXT NOT NULL,
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    kind               TEXT NOT NULL CHECK (kind IN ('goal', 'asset', 'intent', 'fact', 'finding')),
    ref_id             TEXT,
    label              TEXT NOT NULL,
    state              TEXT NOT NULL DEFAULT '',
    payload_json       TEXT NOT NULL DEFAULT '{}',
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    PRIMARY KEY (task_id, id)
);

CREATE TABLE offensive_exploration_edges (
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    src                TEXT NOT NULL,
    dst                TEXT NOT NULL,
    relation           TEXT NOT NULL,                     -- plans | anchors | requires | produces | supports | contradicts
    meta_json          TEXT NOT NULL DEFAULT '{}',
    created_at         TEXT NOT NULL,
    PRIMARY KEY (task_id, src, dst, relation)
);
CREATE INDEX ix_offensive_edges_task ON offensive_exploration_edges (task_id);

CREATE TABLE offensive_evidence (
    id                 TEXT PRIMARY KEY,
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    intent_id          TEXT REFERENCES offensive_intents(id) ON DELETE SET NULL,
    kind               TEXT NOT NULL CHECK (kind IN ('raw_stdout', 'raw_stderr', 'parsed', 'log', 'report', 'screenshot')),
    rel_path           TEXT NOT NULL,
    sha256             TEXT NOT NULL,
    size_bytes         INTEGER NOT NULL,
    sensitive          INTEGER NOT NULL DEFAULT 0,
    description        TEXT,
    created_at         TEXT NOT NULL,
    UNIQUE (task_id, rel_path)
);
CREATE INDEX ix_offensive_evidence_intent ON offensive_evidence (intent_id);

CREATE TABLE offensive_events (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id            TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    intent_id          TEXT,
    ts                 TEXT NOT NULL,
    level              TEXT NOT NULL,
    event              TEXT NOT NULL,
    message            TEXT,
    context_json       TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX ix_offensive_events_task ON offensive_events (task_id, ts);
