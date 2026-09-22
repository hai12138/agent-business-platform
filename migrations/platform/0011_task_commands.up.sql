ALTER TABLE platform_runtime.commands DROP CONSTRAINT IF EXISTS commands_kind_check;
ALTER TABLE platform_runtime.commands ADD CONSTRAINT commands_kind_check
    CHECK (kind IN ('deploy', 'start', 'task'));
CREATE TABLE IF NOT EXISTS platform_runtime.task_commands (
    id uuid PRIMARY KEY REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    task_id uuid NOT NULL REFERENCES platform_runtime.human_tasks(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE INDEX IF NOT EXISTS task_command_instance ON platform_runtime.task_commands(instance_id);
CREATE OR REPLACE TRIGGER immutable_task_command BEFORE UPDATE OR DELETE ON platform_runtime.task_commands
FOR EACH ROW EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE TRIGGER immutable_task_command_truncate BEFORE TRUNCATE ON platform_runtime.task_commands
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE FUNCTION platform_runtime.guard_command()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'command evidence is retained' USING ERRCODE = 'P1011';
    END IF;
    IF ROW(NEW.id, NEW.target_id, NEW.business_id, NEW.version_id, NEW.actor_id, NEW.kind,
           NEW.key, NEW.request_hash, NEW.trace_id, NEW.created_at)
       IS DISTINCT FROM ROW(OLD.id, OLD.target_id, OLD.business_id, OLD.version_id, OLD.actor_id,
           OLD.kind, OLD.key, OLD.request_hash, OLD.trace_id, OLD.created_at)
       OR NEW.revision <> OLD.revision + 1
       OR NOT ((OLD.state = 'pending' AND NEW.state IN ('dispatching', 'failed'))
           OR (OLD.state = 'dispatching' AND NEW.state IN ('succeeded', 'failed', 'outcome_unknown'))
           OR (OLD.state = 'outcome_unknown' AND NEW.state = 'succeeded')) THEN
        RAISE EXCEPTION 'command identity, revision or state conflict' USING ERRCODE = 'P1011';
    END IF;
    RETURN NEW;
END;
$$;
CREATE OR REPLACE TRIGGER command_guard BEFORE UPDATE OR DELETE ON platform_runtime.commands
FOR EACH ROW EXECUTE FUNCTION platform_runtime.guard_command();
CREATE OR REPLACE TRIGGER command_truncate_guard BEFORE TRUNCATE ON platform_runtime.commands
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
