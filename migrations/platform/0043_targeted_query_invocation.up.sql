-- Add target references without rewriting any immutable 0037 invocation payload/hash.
ALTER TABLE platform_agent.invocations
    ADD COLUMN IF NOT EXISTS target_instance_id uuid
        REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS target_task_id uuid
        REFERENCES platform_runtime.human_tasks(id) ON DELETE RESTRICT;

CREATE OR REPLACE FUNCTION platform_agent.invocation_target_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE mapping jsonb; target uuid; instance_id uuid;
BEGIN
    SELECT payload->'mapping' INTO mapping FROM platform_publication.candidates
        WHERE id=NEW.candidate_id;
    target := (NEW.payload->'request'->>'target_id')::uuid;
    IF mapping->>'operation'='instances' THEN
        IF NEW.payload->'request' ? 'target_id' OR NEW.target_instance_id IS NOT NULL
            OR NEW.target_task_id IS NOT NULL THEN
            RAISE EXCEPTION 'collection Query target mismatch' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF target IS NULL OR mapping->>'operation' NOT IN ('instance','task') THEN
        RAISE EXCEPTION 'exact Query target required' USING ERRCODE='23514';
    END IF;
    IF mapping->>'operation'='task' THEN
        SELECT task.instance_id INTO instance_id FROM platform_runtime.human_tasks task
            WHERE task.id=target AND task.node_id=mapping->>'node_id';
        IF instance_id IS NULL THEN
            RAISE EXCEPTION 'Query task target mismatch' USING ERRCODE='23514';
        END IF;
        IF NEW.target_task_id IS NOT NULL AND NEW.target_task_id<>target THEN
            RAISE EXCEPTION 'Query task reference mismatch' USING ERRCODE='23514';
        END IF;
        NEW.target_task_id := target;
    ELSE
        instance_id := target;
        IF NEW.target_task_id IS NOT NULL THEN
            RAISE EXCEPTION 'Query instance target mismatch' USING ERRCODE='23514';
        END IF;
    END IF;
    IF NEW.target_instance_id IS NOT NULL AND NEW.target_instance_id<>instance_id THEN
        RAISE EXCEPTION 'Query instance reference mismatch' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_runtime.instances instance
        WHERE instance.id=instance_id AND instance.business_id=NEW.business_id
        AND instance.version_id=NEW.business_version_id) THEN
        RAISE EXCEPTION 'Query target version mismatch' USING ERRCODE='23514';
    END IF;
    NEW.target_instance_id := instance_id;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER invocation_target BEFORE INSERT ON platform_agent.invocations
FOR EACH ROW EXECUTE FUNCTION platform_agent.invocation_target_guard();

CREATE OR REPLACE FUNCTION platform_agent.query_receipt_target_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE invocation platform_agent.invocations%ROWTYPE; data jsonb;
BEGIN
    SELECT * INTO invocation FROM platform_agent.invocations WHERE id=NEW.invocation_id;
    IF invocation.target_instance_id IS NULL THEN RETURN NEW; END IF;
    data := NEW.payload->'result'->'data';
    IF (data->'summary'->>'id')::uuid IS DISTINCT FROM invocation.target_instance_id
        OR (data->'summary'->>'business_id')::uuid IS DISTINCT FROM invocation.business_id
        OR (data->'summary'->>'version_id')::uuid IS DISTINCT FROM invocation.business_version_id THEN
        RAISE EXCEPTION 'Query receipt instance target mismatch' USING ERRCODE='23514';
    END IF;
    IF invocation.target_task_id IS NOT NULL THEN
        IF (data->'task'->>'id')::uuid IS DISTINCT FROM invocation.target_task_id
            OR (data->'task'->>'instance_id')::uuid IS DISTINCT FROM invocation.target_instance_id THEN
            RAISE EXCEPTION 'Query receipt task target mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF data ? 'task' THEN
        RAISE EXCEPTION 'Query receipt shape mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER query_receipt_target BEFORE INSERT ON platform_agent.query_receipts
FOR EACH ROW EXECUTE FUNCTION platform_agent.query_receipt_target_guard();
