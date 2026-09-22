-- Only part of the guarded disposable Runtime down bundle (0010 -> 0009 -> 0008).
-- Operational rollback retains task and event evidence instead of running this script.
DROP TABLE IF EXISTS platform_runtime.task_participants;
DROP TABLE IF EXISTS platform_runtime.human_tasks;
DROP FUNCTION IF EXISTS platform_runtime.guard_participant();
DROP FUNCTION IF EXISTS platform_runtime.guard_human_task();
ALTER TABLE platform_runtime.events DROP COLUMN IF EXISTS instance_id;
ALTER TABLE platform_runtime.events DROP COLUMN IF EXISTS source;
-- Do not invent actors for retained engine observations; 0008 drops test-only events atomically.
