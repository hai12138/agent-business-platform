-- Additive batch routing evaluation aggregate; intent classification only, never a capability run.
CREATE TABLE IF NOT EXISTS platform_agent.routing_evaluation_runs (
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_configurations(id) ON DELETE RESTRICT,
    configuration_revision bigint NOT NULL CHECK (configuration_revision>0),
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    model_evidence_hash text NOT NULL CHECK (model_evidence_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (id,integrity_hash),
    UNIQUE (id,actor_id,agent_version_id),
    UNIQUE (configuration_id,actor_id,key),
    FOREIGN KEY (configuration_id,configuration_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision)
        ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'configuration_revision')::bigint=configuration_revision
        AND payload->>'configuration_digest'=configuration_digest
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash AND payload->>'model_evidence_hash'=model_evidence_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND payload->>'idempotency_key'=key AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
        AND payload->>'channel' IN ('web','h5')
        AND jsonb_typeof(payload->'cases')='array'
        AND jsonb_array_length(payload->'cases') BETWEEN 1 AND 50) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.routing_evaluation_results (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL,
    run_hash text NOT NULL CHECK (run_hash ~ '^[a-f0-9]{64}$'),
    case_index integer NOT NULL CHECK (case_index BETWEEN 0 AND 49),
    conversation_id uuid REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    response_id uuid REFERENCES platform_conversation.assistant_responses(id) ON DELETE RESTRICT,
    response_hash text CHECK (response_hash ~ '^[a-f0-9]{64}$'),
    verdict text NOT NULL CHECK (verdict IN ('passed','failed','error')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (run_id,case_index),
    FOREIGN KEY (run_id,run_hash) REFERENCES platform_agent.routing_evaluation_runs(id,integrity_hash)
        ON DELETE RESTRICT,
    CHECK ((verdict='error') = ((payload->>'error_code') IS NOT NULL)),
    CHECK ((verdict='error') OR (response_id IS NOT NULL AND turn_id IS NOT NULL
        AND conversation_id IS NOT NULL AND response_hash IS NOT NULL
        AND payload->>'outcome' IN ('single_match','ambiguous','no_match','clarification_required'))),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND payload->>'run_hash'=run_hash AND (payload->>'case_index')::integer=case_index
        AND (payload->>'conversation_id')::uuid IS NOT DISTINCT FROM conversation_id
        AND (payload->>'turn_id')::uuid IS NOT DISTINCT FROM turn_id
        AND (payload->>'response_id')::uuid IS NOT DISTINCT FROM response_id
        AND payload->>'response_hash' IS NOT DISTINCT FROM response_hash
        AND payload->>'verdict'=verdict
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash
        AND jsonb_typeof(payload->'selected_publication_ids')='array') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.routing_evaluation_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES platform_agent.routing_evaluation_runs(id) ON DELETE RESTRICT,
    case_index integer NOT NULL CHECK (case_index BETWEEN -1 AND 49),
    operation text NOT NULL CHECK (operation IN
        ('runtime.routing_evaluation_requested','runtime.routing_evaluation_case_recorded',
         'runtime.routing_evaluation_completed')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (run_id,operation,case_index),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND (payload->>'case_index')::integer=case_index
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_run_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE configuration jsonb; version jsonb; capabilities jsonb;
BEGIN
    SELECT history.payload,agent.payload INTO configuration,version
    FROM platform_agent.runtime_configuration_revisions history
    JOIN platform_agent.runtime_configurations current_config ON current_config.id=history.configuration_id
    JOIN platform_agent.versions agent ON agent.id=NEW.agent_version_id
    WHERE history.configuration_id=NEW.configuration_id AND history.revision=NEW.configuration_revision
        AND history.digest=NEW.configuration_digest AND current_config.revision=history.revision
        AND current_config.digest=history.digest AND current_config.payload=history.payload
        AND current_config.agent_id=NEW.agent_id AND current_config.agent_version_id=NEW.agent_version_id
        AND current_config.agent_hash=NEW.agent_hash AND agent.agent_id=NEW.agent_id
        AND agent.hash=NEW.agent_hash;
    IF configuration IS NULL OR version IS NULL
        OR NOT ((configuration->'policy'->'channels') @> jsonb_build_array(NEW.payload->>'channel'))
        OR (NEW.payload->'capabilities') IS DISTINCT FROM version->'capabilities'
        OR (NEW.payload->'model_evidence'->'policy') IS DISTINCT FROM version->'configuration'->'model_policy'
        OR version->'configuration'->'model_policy' IS NULL
        OR version->'configuration'->'model_policy'='null'::jsonb THEN
        RAISE EXCEPTION 'routing evaluation run source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT COALESCE(jsonb_agg(payload ORDER BY position),'[]'::jsonb) INTO capabilities
    FROM platform_agent.version_capabilities WHERE version_id=NEW.agent_version_id;
    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'routing evaluation capability set mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(NEW.payload->'cases') item
        WHERE item->>'expected_publication_id' IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.payload->'capabilities') capability
            WHERE capability->>'publication_id'=item->>'expected_publication_id')) THEN
        RAISE EXCEPTION 'routing evaluation expected capability invalid' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_result_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE run platform_agent.routing_evaluation_runs%ROWTYPE;
BEGIN
    SELECT * INTO run FROM platform_agent.routing_evaluation_runs WHERE id=NEW.run_id;
    IF run.id IS NULL OR run.integrity_hash<>NEW.run_hash OR run.actor_id<>NEW.actor_id
        OR run.trace_id<>NEW.trace_id
        OR NEW.case_index>=jsonb_array_length(run.payload->'cases') THEN
        RAISE EXCEPTION 'routing evaluation result source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.conversation_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.heads conversation
        WHERE conversation.id=NEW.conversation_id AND conversation.owner_id=run.actor_id
        AND conversation.configuration_id=run.configuration_id
        AND conversation.agent_version_id=run.agent_version_id
        AND conversation.agent_hash=run.agent_hash AND conversation.mode='candidate_test') THEN
        RAISE EXCEPTION 'routing evaluation conversation mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.turn_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.turns turn
        WHERE turn.id=NEW.turn_id AND turn.conversation_id=NEW.conversation_id
        AND turn.owner_id=run.actor_id AND turn.agent_version_id=run.agent_version_id) THEN
        RAISE EXCEPTION 'routing evaluation turn mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.response_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.assistant_responses response
        WHERE response.id=NEW.response_id AND response.turn_id=NEW.turn_id
        AND response.conversation_id=NEW.conversation_id AND response.owner_id=run.actor_id
        AND response.integrity_hash=NEW.response_hash) THEN
        RAISE EXCEPTION 'routing evaluation response mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE total integer; recorded integer;
BEGIN
    SELECT jsonb_array_length(payload->'cases') INTO total FROM platform_agent.routing_evaluation_runs
    WHERE id=NEW.run_id AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id;
    IF total IS NULL THEN
        RAISE EXCEPTION 'routing evaluation event source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.operation='runtime.routing_evaluation_requested' AND NEW.case_index<>-1)
        OR (NEW.operation='runtime.routing_evaluation_completed' AND NEW.case_index<>-1)
        OR (NEW.operation='runtime.routing_evaluation_case_recorded' AND (NEW.case_index<0
            OR NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_results
                WHERE run_id=NEW.run_id AND case_index=NEW.case_index
                AND created_at=(NEW.payload->>'occurred_at')::timestamptz))) THEN
        RAISE EXCEPTION 'routing evaluation event stage mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.operation='runtime.routing_evaluation_completed' THEN
        SELECT count(*) INTO recorded FROM platform_agent.routing_evaluation_results
        WHERE run_id=NEW.run_id;
        IF recorded<>total THEN
            RAISE EXCEPTION 'routing evaluation incomplete' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_run_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_outbox
        WHERE run_id=NEW.id AND operation='runtime.routing_evaluation_requested'
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'routing evaluation run event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_result_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_outbox
        WHERE run_id=NEW.run_id AND operation='runtime.routing_evaluation_case_recorded'
        AND case_index=NEW.case_index AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'routing evaluation result event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER routing_evaluation_run_source BEFORE INSERT ON platform_agent.routing_evaluation_runs
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_evaluation_run_source_guard();
CREATE OR REPLACE TRIGGER routing_evaluation_run_change BEFORE UPDATE OR DELETE ON platform_agent.routing_evaluation_runs
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_evaluation_run_truncate BEFORE TRUNCATE ON platform_agent.routing_evaluation_runs
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS routing_evaluation_run_event ON platform_agent.routing_evaluation_runs;
CREATE CONSTRAINT TRIGGER routing_evaluation_run_event AFTER INSERT ON platform_agent.routing_evaluation_runs
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.routing_evaluation_run_event_complete();
CREATE OR REPLACE TRIGGER routing_evaluation_result_source BEFORE INSERT ON platform_agent.routing_evaluation_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_evaluation_result_guard();
CREATE OR REPLACE TRIGGER routing_evaluation_result_change BEFORE UPDATE OR DELETE ON platform_agent.routing_evaluation_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_evaluation_result_truncate BEFORE TRUNCATE ON platform_agent.routing_evaluation_results
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS routing_evaluation_result_event ON platform_agent.routing_evaluation_results;
CREATE CONSTRAINT TRIGGER routing_evaluation_result_event AFTER INSERT ON platform_agent.routing_evaluation_results
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.routing_evaluation_result_event_complete();
CREATE OR REPLACE TRIGGER routing_evaluation_event_source BEFORE INSERT ON platform_agent.routing_evaluation_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_evaluation_event_guard();
CREATE OR REPLACE TRIGGER routing_evaluation_event_change BEFORE UPDATE OR DELETE ON platform_agent.routing_evaluation_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_evaluation_event_truncate BEFORE TRUNCATE ON platform_agent.routing_evaluation_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
