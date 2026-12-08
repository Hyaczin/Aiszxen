-- Milestone 15: goal-driven navigation. Persist the task's working plan (subgoals) so the
-- deterministic planner and the LLM navigator share a single, durable notion of progress.

ALTER TABLE offensive_tasks ADD COLUMN plan_json TEXT NOT NULL DEFAULT '{}';
