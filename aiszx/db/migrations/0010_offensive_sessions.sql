-- Milestone 14: Metasploit session management (persistent shells).

CREATE TABLE offensive_sessions (
    id              TEXT PRIMARY KEY,                  -- OS-xxxxxxxxxxxx
    task_id         TEXT NOT NULL REFERENCES offensive_tasks(id) ON DELETE CASCADE,
    msf_session_id  TEXT NOT NULL,                     -- Metasploit session id ("1")
    host            TEXT NOT NULL,
    kind            TEXT NOT NULL,                     -- meterpreter | shell
    via             TEXT,                              -- intent id that opened the session
    opened_at       TEXT NOT NULL,
    closed_at       TEXT
);
CREATE INDEX ix_offensive_sessions_task ON offensive_sessions (task_id);
