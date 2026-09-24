CREATE TABLE IF NOT EXISTS platform_publication.action_intents (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL,
    digest text NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    command_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    key text NOT NULL CHECK (length(key) BETWEEN 1 AND 160),
    payload jsonb NOT NULL,
    UNIQUE (actor_id,key),
    UNIQUE (id,candidate_id,digest),
    FOREIGN KEY (candidate_id,digest) REFERENCES platform_publication.candidates(id,digest),
    FOREIGN KEY (command_id,id) REFERENCES platform_runtime.command_admissions(command_id,reference_id),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND payload->>'digest'=digest AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'command_id')::uuid=command_id AND payload->>'mode'='candidate_test'
        AND payload->'input'->>'idempotency_key'=key AND (payload->'input'->>'confirmed')::boolean
        AND payload->>'request_hash' ~ '^[a-f0-9]{64}$') IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_publication.action_intent_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE command platform_runtime.commands%ROWTYPE; candidate jsonb;
BEGIN
    SELECT * INTO command FROM platform_runtime.commands WHERE id=NEW.command_id;
    SELECT payload INTO candidate FROM platform_publication.candidates WHERE id=NEW.candidate_id;
    IF command.state<>'pending' OR command.actor_id<>NEW.actor_id
        OR command.business_id<>(candidate->'mapping'->>'business_id')::uuid
        OR command.version_id<>(candidate->'mapping'->>'business_version_id')::uuid
        OR candidate->'declaration'->>'kind'<>'Action'
        OR candidate->'mapping'->>'operation'<>NEW.payload->'input'->>'kind'
        OR NOT EXISTS (SELECT 1 FROM platform_runtime.command_admissions
            WHERE command_id=NEW.command_id AND reference_id=NEW.id AND authority='business_capability') THEN
        RAISE EXCEPTION 'action intent association mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.payload->'input'->>'kind'='start' THEN
        IF command.kind<>'start' OR NOT EXISTS (SELECT 1 FROM platform_runtime.instances
            WHERE id=command.target_id AND applicant_id=NEW.actor_id AND source='admin_test'
            AND deployment_id=(NEW.payload->'input'->>'deployment_id')::uuid
            AND fields=NEW.payload->'input'->'fields') THEN
            RAISE EXCEPTION 'start intent association mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.payload->'input'->>'kind'='task_action' THEN
        IF command.kind<>'task' OR command.target_id<>(NEW.payload->'input'->>'task_id')::uuid
            OR NOT EXISTS (SELECT 1 FROM platform_runtime.task_commands WHERE id=command.id
                AND (payload->'request') - 'idempotency_key'=(NEW.payload->'input') - ARRAY['kind','task_id','idempotency_key']
                AND payload->'before'->>'node_id'=candidate->'mapping'->>'node_id'
                AND payload->'request'->>'action'=candidate->'mapping'->>'task_action') THEN
            RAISE EXCEPTION 'task intent association mismatch' USING ERRCODE='23514';
        END IF;
    ELSE
        RAISE EXCEPTION 'action kind required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER action_intent_source BEFORE INSERT ON platform_publication.action_intents
FOR EACH ROW EXECUTE FUNCTION platform_publication.action_intent_source_guard();
CREATE OR REPLACE TRIGGER action_intent_change BEFORE UPDATE OR DELETE ON platform_publication.action_intents
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER action_intent_truncate BEFORE TRUNCATE ON platform_publication.action_intents
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
