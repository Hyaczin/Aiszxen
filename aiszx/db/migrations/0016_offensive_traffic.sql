-- Recording-proxy evidence binding for novel (sandboxed) actions.
--
-- Captured request/response hashes from the MITM proxy are bound to an intent so that every
-- sandboxed action's traffic is part of the evidence chain. This is the persistence half of the
-- proposal's ``traffic_evidence`` table; the capture itself happens in the sandbox runtime.

CREATE TABLE offensive_traffic (
    id          TEXT PRIMARY KEY,
    task_id     TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    intent_id   TEXT REFERENCES offensive_intents(id) ON DELETE SET NULL,
    method      TEXT,
    url         TEXT,
    host        TEXT,
    req_hash    TEXT NOT NULL,
    resp_hash   TEXT NOT NULL,
    captured_at TEXT NOT NULL
);
CREATE INDEX ix_offensive_traffic_task ON offensive_traffic (task_id, captured_at);
CREATE INDEX ix_offensive_traffic_intent ON offensive_traffic (intent_id);
