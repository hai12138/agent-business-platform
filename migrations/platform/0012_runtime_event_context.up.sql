-- Additive metadata; existing immutable event facts are not rewritten.
ALTER TABLE platform_runtime.events
    ADD COLUMN IF NOT EXISTS node_id text,
    ADD COLUMN IF NOT EXISTS outcome text,
    ADD COLUMN IF NOT EXISTS cause_event_id uuid REFERENCES platform_runtime.events(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS from_status_id uuid,
    ADD COLUMN IF NOT EXISTS to_status_id uuid,
    ADD COLUMN IF NOT EXISTS error_code text,
    ADD COLUMN IF NOT EXISTS engine_occurrence_id text;
CREATE UNIQUE INDEX IF NOT EXISTS runtime_engine_occurrence
    ON platform_runtime.events(instance_id, event_type, engine_occurrence_id)
    WHERE engine_occurrence_id IS NOT NULL;
