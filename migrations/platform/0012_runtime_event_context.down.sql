-- Disposable test reset only. Operational rollback retains all event evidence.
DROP INDEX IF EXISTS platform_runtime.runtime_engine_occurrence;
ALTER TABLE platform_runtime.events
    DROP COLUMN IF EXISTS engine_occurrence_id RESTRICT,
    DROP COLUMN IF EXISTS error_code RESTRICT,
    DROP COLUMN IF EXISTS to_status_id RESTRICT,
    DROP COLUMN IF EXISTS from_status_id RESTRICT,
    DROP COLUMN IF EXISTS cause_event_id RESTRICT,
    DROP COLUMN IF EXISTS outcome RESTRICT,
    DROP COLUMN IF EXISTS node_id RESTRICT;
