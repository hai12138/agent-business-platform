-- Append-only technical observation evidence; no Business Status or engine-private state.
CREATE TABLE IF NOT EXISTS platform_runtime.diagnostics (
    id uuid PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    scope text NOT NULL CHECK (scope IN ('workflow_observation', 'task_observation', 'timer_execution')),
    revision integer NOT NULL CHECK (revision > 0),
    failure jsonb CHECK (failure IS NULL OR jsonb_typeof(failure) = 'object'),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.events(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL,
    UNIQUE (instance_id, scope, revision)
);
CREATE OR REPLACE TRIGGER immutable_diagnostic BEFORE UPDATE OR DELETE ON platform_runtime.diagnostics
FOR EACH ROW EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE TRIGGER immutable_diagnostic_truncate BEFORE TRUNCATE ON platform_runtime.diagnostics
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
