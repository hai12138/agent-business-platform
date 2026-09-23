CREATE SCHEMA IF NOT EXISTS platform_capability_workflow;
CREATE TABLE IF NOT EXISTS platform_capability_workflow.occurrences (
    id uuid PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    invocation_id uuid NOT NULL UNIQUE REFERENCES platform_capability_runtime.invocations(id) ON DELETE RESTRICT,
    occurrence_id text NOT NULL CHECK (length(occurrence_id) BETWEEN 1 AND 200),
    execution_id text NOT NULL CHECK (length(execution_id) BETWEEN 1 AND 200),
    node_id text NOT NULL CHECK (length(node_id) BETWEEN 1 AND 160),
    state text NOT NULL CHECK (state IN ('waiting','resuming','unknown','resumed')),
    revision integer NOT NULL CHECK (revision > 0),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    UNIQUE (instance_id, occurrence_id)
);
CREATE OR REPLACE FUNCTION platform_capability_workflow.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'workflow capability history is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_capability_workflow.guard_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.id <> OLD.id OR NEW.instance_id <> OLD.instance_id
       OR NEW.invocation_id <> OLD.invocation_id OR NEW.occurrence_id <> OLD.occurrence_id
       OR NEW.execution_id <> OLD.execution_id OR NEW.node_id <> OLD.node_id
       OR NEW.created_at <> OLD.created_at OR NEW.revision <> OLD.revision + 1
       OR NOT ((OLD.state='waiting' AND NEW.state='resuming')
           OR (OLD.state='resuming' AND NEW.state IN ('unknown','resumed'))
           OR (OLD.state='unknown' AND NEW.state='resumed')) THEN
        RAISE EXCEPTION 'workflow capability transition prohibited' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER occurrence_guard BEFORE UPDATE OR DELETE ON platform_capability_workflow.occurrences
FOR EACH ROW EXECUTE FUNCTION platform_capability_workflow.guard_change();
CREATE OR REPLACE TRIGGER occurrence_truncate BEFORE TRUNCATE ON platform_capability_workflow.occurrences
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_workflow.reject_change();
