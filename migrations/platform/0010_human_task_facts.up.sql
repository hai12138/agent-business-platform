-- Additive platform facts; observations never impersonate a Human command.
ALTER TABLE platform_runtime.events ALTER COLUMN actor_id DROP NOT NULL;
ALTER TABLE platform_runtime.events ALTER COLUMN command_id DROP NOT NULL;
ALTER TABLE platform_runtime.events ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'human'
    CHECK (source IN ('human', 'engine', 'system'));
ALTER TABLE platform_runtime.events ADD COLUMN IF NOT EXISTS instance_id uuid
    REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT;
CREATE INDEX IF NOT EXISTS runtime_instance_events ON platform_runtime.events(instance_id, occurred_at);

CREATE TABLE IF NOT EXISTS platform_runtime.human_tasks (
    id uuid PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    engine_task_id text NOT NULL UNIQUE,
    node_id text NOT NULL,
    state text NOT NULL CHECK (state IN ('unclaimed', 'assigned', 'in_progress', 'completed', 'cancelled', 'intervention_required')),
    candidate_ids uuid[] NOT NULL DEFAULT '{}',
    pending_command_id uuid REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision > 0),
    error_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS runtime_instance_tasks ON platform_runtime.human_tasks(instance_id, created_at);
CREATE TABLE IF NOT EXISTS platform_runtime.task_participants (
    id uuid PRIMARY KEY,
    task_id uuid NOT NULL REFERENCES platform_runtime.human_tasks(id) ON DELETE RESTRICT,
    user_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    placement text NOT NULL CHECK (placement IN ('original', 'before', 'after', 'parallel')),
    state text NOT NULL CHECK (state IN ('active', 'waiting', 'delegated', 'awaiting_confirmation', 'completed', 'closed')),
    delegate_id uuid REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    delegated_outcome text,
    outcome text,
    "order" integer NOT NULL CHECK ("order" >= 0)
);
CREATE OR REPLACE FUNCTION platform_runtime.guard_human_task()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'task facts are retained' USING ERRCODE = 'P1010';
    END IF;
    IF TG_OP = 'INSERT' AND NOT EXISTS (
        SELECT 1 FROM platform_runtime.instances i
        JOIN platform_business.versions v ON v.id = i.version_id
        CROSS JOIN LATERAL jsonb_array_elements(v.snapshot->'blueprint'->'runtime_definition'->'human_tasks') task
        WHERE i.id = NEW.instance_id AND i.process_instance_id IS NOT NULL
          AND i.workflow_state IN ('running', 'intervention_required')
          AND task->>'node_id' = NEW.node_id
    ) THEN
        RAISE EXCEPTION 'task requires exact running instance and versioned node' USING ERRCODE = 'P1010';
    END IF;
    IF TG_OP = 'UPDATE' AND (
        ROW(NEW.id, NEW.instance_id, NEW.engine_task_id, NEW.node_id, NEW.created_at)
        IS DISTINCT FROM ROW(OLD.id, OLD.instance_id, OLD.engine_task_id, OLD.node_id, OLD.created_at)
        OR NEW.revision <> OLD.revision + 1
        OR OLD.state IN ('completed', 'cancelled')
    ) THEN
        RAISE EXCEPTION 'task association, revision or terminal conflict' USING ERRCODE = 'P1010';
    END IF;
    RETURN NEW;
END;
$$;
CREATE OR REPLACE TRIGGER task_guard BEFORE INSERT OR UPDATE OR DELETE ON platform_runtime.human_tasks
FOR EACH ROW EXECUTE FUNCTION platform_runtime.guard_human_task();
CREATE OR REPLACE TRIGGER task_truncate_guard BEFORE TRUNCATE ON platform_runtime.human_tasks
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE FUNCTION platform_runtime.guard_participant()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'participant facts are retained' USING ERRCODE = 'P1010';
    END IF;
    IF TG_OP = 'UPDATE' AND (
        ROW(NEW.id, NEW.task_id, NEW.user_id, NEW.placement, NEW."order")
        IS DISTINCT FROM ROW(OLD.id, OLD.task_id, OLD.user_id, OLD.placement, OLD."order")
        OR (OLD.state IN ('completed', 'closed') AND NEW IS DISTINCT FROM OLD)
    ) THEN
        RAISE EXCEPTION 'participant identity or completed fact is immutable' USING ERRCODE = 'P1010';
    END IF;
    RETURN NEW;
END;
$$;
CREATE OR REPLACE TRIGGER participant_guard BEFORE UPDATE OR DELETE ON platform_runtime.task_participants
FOR EACH ROW EXECUTE FUNCTION platform_runtime.guard_participant();
CREATE OR REPLACE TRIGGER participant_truncate_guard BEFORE TRUNCATE ON platform_runtime.task_participants
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
