-- CR-PLATFORM-SIMPLIFY-001 5d-2: model-generated routing test cases. Three new immutable tables,
-- the 'routing_case_generation' provider claim source and its routing-case-generation/1
-- execution profile guard branches. The existing guard text is only extended at three anchors.
CREATE TABLE IF NOT EXISTS platform_agent.routing_case_generations (
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_configurations(id) ON DELETE RESTRICT,
    configuration_revision bigint NOT NULL CHECK (configuration_revision>0),
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (id,integrity_hash),
    UNIQUE (configuration_id,actor_id,key),
    FOREIGN KEY (configuration_id,configuration_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision)
        ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'configuration_revision')::bigint=configuration_revision
        AND payload->>'configuration_digest'=configuration_digest
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND payload->>'idempotency_key'=key AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
        AND payload->>'channel' IN ('web','h5')
        AND (payload->>'positives_per_capability')::integer BETWEEN 1 AND 5
        AND (payload->>'negative_count')::integer BETWEEN 0 AND 10
        AND jsonb_array_length(payload->'capabilities') BETWEEN 1 AND 50
        AND jsonb_array_length(payload->'capabilities')*(payload->>'positives_per_capability')::integer
            +(payload->>'negative_count')::integer<=50
        AND jsonb_typeof(payload->'model')='object') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.routing_case_results (
    id uuid PRIMARY KEY,
    generation_id uuid NOT NULL UNIQUE,
    generation_hash text NOT NULL CHECK (generation_hash ~ '^[a-f0-9]{64}$'),
    error_code text CHECK (char_length(error_code) BETWEEN 1 AND 120),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (generation_id,generation_hash)
        REFERENCES platform_agent.routing_case_generations(id,integrity_hash) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'generation_id')::uuid=generation_id
        AND payload->>'generation_hash'=generation_hash
        AND payload->>'error_code' IS NOT DISTINCT FROM error_code
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash
        AND jsonb_typeof(payload->'positives')='array' AND jsonb_typeof(payload->'negatives')='array'
        AND (error_code IS NULL)=(jsonb_array_length(payload->'positives')>0)
        AND (error_code IS NULL OR (jsonb_array_length(payload->'positives')=0
            AND jsonb_array_length(payload->'negatives')=0))) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.routing_case_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    generation_id uuid NOT NULL REFERENCES platform_agent.routing_case_generations(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN
        ('runtime.routing_case_generation_requested','runtime.routing_case_generation_completed')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (generation_id,operation),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'generation_id')::uuid=generation_id
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.routing_case_generation_source_guard()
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
        OR (NEW.payload->'capabilities') IS DISTINCT FROM version->'capabilities' THEN
        RAISE EXCEPTION 'routing case generation source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT COALESCE(jsonb_agg(payload ORDER BY position),'[]'::jsonb) INTO capabilities
    FROM platform_agent.version_capabilities WHERE version_id=NEW.agent_version_id;
    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'routing case generation capability set mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_case_result_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE generation platform_agent.routing_case_generations%ROWTYPE; expected integer;
BEGIN
    SELECT * INTO generation FROM platform_agent.routing_case_generations WHERE id=NEW.generation_id;
    IF generation.id IS NULL OR generation.integrity_hash<>NEW.generation_hash
        OR generation.actor_id<>NEW.actor_id OR generation.trace_id<>NEW.trace_id THEN
        RAISE EXCEPTION 'routing case result source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.error_code IS NULL THEN
        expected:=jsonb_array_length(generation.payload->'capabilities')
            *(generation.payload->>'positives_per_capability')::integer;
        IF jsonb_array_length(NEW.payload->'positives')<>expected
            OR jsonb_array_length(NEW.payload->'negatives')<>(generation.payload->>'negative_count')::integer
            OR EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.payload->'positives') item
                WHERE NOT EXISTS (SELECT 1 FROM jsonb_array_elements(generation.payload->'capabilities') capability
                    WHERE capability->>'publication_id'=item->>'publication_id')) THEN
            RAISE EXCEPTION 'routing case result content mismatch' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_case_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_case_generations
        WHERE id=NEW.generation_id AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'routing case event source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.operation='runtime.routing_case_generation_completed' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.routing_case_results
        WHERE generation_id=NEW.generation_id AND created_at=(NEW.payload->>'occurred_at')::timestamptz) THEN
        RAISE EXCEPTION 'routing case event stage mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_case_generation_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_case_outbox
        WHERE generation_id=NEW.id AND operation='runtime.routing_case_generation_requested'
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'routing case generation event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_case_result_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_case_outbox
        WHERE generation_id=NEW.generation_id AND operation='runtime.routing_case_generation_completed'
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'routing case result event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER routing_case_generation_source BEFORE INSERT ON platform_agent.routing_case_generations
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_case_generation_source_guard();
CREATE OR REPLACE TRIGGER routing_case_generation_change BEFORE UPDATE OR DELETE ON platform_agent.routing_case_generations
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_case_generation_truncate BEFORE TRUNCATE ON platform_agent.routing_case_generations
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS routing_case_generation_event ON platform_agent.routing_case_generations;
CREATE CONSTRAINT TRIGGER routing_case_generation_event AFTER INSERT ON platform_agent.routing_case_generations
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.routing_case_generation_event_complete();
CREATE OR REPLACE TRIGGER routing_case_result_source BEFORE INSERT ON platform_agent.routing_case_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_case_result_guard();
CREATE OR REPLACE TRIGGER routing_case_result_change BEFORE UPDATE OR DELETE ON platform_agent.routing_case_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_case_result_truncate BEFORE TRUNCATE ON platform_agent.routing_case_results
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS routing_case_result_event ON platform_agent.routing_case_results;
CREATE CONSTRAINT TRIGGER routing_case_result_event AFTER INSERT ON platform_agent.routing_case_results
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.routing_case_result_event_complete();
CREATE OR REPLACE TRIGGER routing_case_event_source BEFORE INSERT ON platform_agent.routing_case_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_case_event_guard();
CREATE OR REPLACE TRIGGER routing_case_event_change BEFORE UPDATE OR DELETE ON platform_agent.routing_case_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_case_event_truncate BEFORE TRUNCATE ON platform_agent.routing_case_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();

ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation'));

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$        IF source.environment IS DISTINCT FROM 'TEST' OR source.disabled IS DISTINCT FROM false
            OR source.revision IS DISTINCT FROM NEW.registry_revision$b1$,
$a1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'routing-case-generation/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'routing-case-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF source.environment IS DISTINCT FROM 'TEST' OR source.disabled IS DISTINCT FROM false
            OR source.revision IS DISTINCT FROM NEW.registry_revision$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$b2$,
$a2$    IF (NEW.source='routing_case_generation') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'routing-case-generation/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$    ELSIF NEW.source='agent_intent' THEN$b3$,
$a3$    ELSIF NEW.source='routing_case_generation' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_agent.routing_case_generations g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_agent.routing_case_results x WHERE x.generation_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='agent_intent' THEN$a3$),
    (4, 'platform_provider_execution.source_guard()',
$b4$                        configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1')$b4$,
$a4$                        configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1')$a4$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'routing case guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
