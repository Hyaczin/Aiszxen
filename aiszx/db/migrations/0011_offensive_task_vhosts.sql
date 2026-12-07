-- Milestone 14 follow-up: accepted virtual hosts on offensive tasks.
ALTER TABLE offensive_tasks ADD COLUMN vhosts_json TEXT NOT NULL DEFAULT '[]';
