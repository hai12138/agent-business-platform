-- CR-PLATFORM-SIMPLIFY-001 5g: model-proposed agent failure diagnoses. Three new immutable
-- tables, the 'routing_failure_diagnosis' provider claim source and its
-- routing-failure-diagnosis/1 execution profile guard branches. The existing guard text is only
-- extended at four anchors.
CREATE TABLE IF NOT EXISTS platform_agent.failure_diagnoses (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL,
    run_hash text NOT NULL CHECK (run_hash ~ '^[a-f0-9]{64}$'),
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_configurations(id) ON DELETE RESTRICT,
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
    UNIQUE (run_id,actor_id,key),
    FOREIGN KEY (run_id,run_hash)
        REFERENCES platform_agent.routing_evaluation_runs(id,integrity_hash) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND payload->>'run_hash'=run_hash
        AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND payload->>'idempotency_key'=key AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
        AND jsonb_array_length(payload->'capabilities') BETWEEN 1 AND 100
        AND (jsonb_typeof(payload->'model')='object')=(jsonb_array_length(payload->'to_classify')
            +jsonb_array_length(payload->'platform_flow')>0)
        AND jsonb_typeof(payload->'preparation')='array'
        AND char_length(payload->>'current_instruction')<=16000) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.failure_diagnosis_results (
    id uuid PRIMARY KEY,
    diagnosis_id uuid NOT NULL UNIQUE,
    diagnosis_hash text NOT NULL CHECK (diagnosis_hash ~ '^[a-f0-9]{64}$'),
    error_code text CHECK (char_length(error_code) BETWEEN 1 AND 120),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (diagnosis_id,diagnosis_hash)
        REFERENCES platform_agent.failure_diagnoses(id,integrity_hash) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'diagnosis_id')::uuid=diagnosis_id
        AND payload->>'diagnosis_hash'=diagnosis_hash
        AND payload->>'error_code' IS NOT DISTINCT FROM error_code
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash
        AND jsonb_typeof(payload->'cases')='array' AND jsonb_typeof(payload->'corpus_fixes')='array'
        AND jsonb_typeof(payload->'capability_fixes')='array'
        AND (error_code IS NULL OR (jsonb_array_length(payload->'cases')=0
            AND jsonb_array_length(payload->'corpus_fixes')=0
            AND jsonb_array_length(payload->'capability_fixes')=0
            AND payload->>'instruction' IS NULL AND payload->>'flow_request' IS NULL))) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.failure_diagnosis_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    diagnosis_id uuid NOT NULL REFERENCES platform_agent.failure_diagnoses(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN
        ('runtime.failure_diagnosis_requested','runtime.failure_diagnosis_completed')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (diagnosis_id,operation),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'diagnosis_id')::uuid=diagnosis_id
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.failure_diagnosis_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE run platform_agent.routing_evaluation_runs%ROWTYPE; version platform_agent.versions%ROWTYPE;
        capabilities jsonb; recorded integer;
BEGIN
    SELECT * INTO run FROM platform_agent.routing_evaluation_runs WHERE id=NEW.run_id;
    SELECT * INTO version FROM platform_agent.versions WHERE id=NEW.agent_version_id;
    SELECT count(*) INTO recorded FROM platform_agent.routing_evaluation_results WHERE run_id=NEW.run_id;
    IF run.id IS NULL OR version.id IS NULL OR run.integrity_hash<>NEW.run_hash
        OR run.actor_id<>NEW.actor_id OR run.configuration_id<>NEW.configuration_id
        OR run.agent_id<>NEW.agent_id OR run.agent_version_id<>NEW.agent_version_id
        OR run.agent_hash<>NEW.agent_hash OR version.hash<>NEW.agent_hash
        OR recorded<>jsonb_array_length(run.payload->'cases')
        OR (NEW.payload->'capabilities') IS DISTINCT FROM version.payload->'capabilities'
        OR NEW.payload->>'current_instruction'
            IS DISTINCT FROM COALESCE(version.payload->'configuration'->>'instruction','') THEN
        RAISE EXCEPTION 'failure diagnosis source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT COALESCE(jsonb_agg(payload ORDER BY position),'[]'::jsonb) INTO capabilities
    FROM platform_agent.version_capabilities WHERE version_id=NEW.agent_version_id;
    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'failure diagnosis capability set mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.failure_diagnosis_result_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE repair platform_agent.failure_diagnoses%ROWTYPE;
BEGIN
    SELECT * INTO repair FROM platform_agent.failure_diagnoses WHERE id=NEW.diagnosis_id;
    IF repair.id IS NULL OR repair.integrity_hash<>NEW.diagnosis_hash
        OR repair.actor_id<>NEW.actor_id OR repair.trace_id<>NEW.trace_id THEN
        RAISE EXCEPTION 'failure diagnosis result source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.failure_diagnosis_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.failure_diagnoses
        WHERE id=NEW.diagnosis_id AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'failure diagnosis event source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.operation='runtime.failure_diagnosis_completed' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.failure_diagnosis_results
        WHERE diagnosis_id=NEW.diagnosis_id AND created_at=(NEW.payload->>'occurred_at')::timestamptz) THEN
        RAISE EXCEPTION 'failure diagnosis event stage mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.failure_diagnosis_request_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.failure_diagnosis_outbox
        WHERE diagnosis_id=NEW.id AND operation='runtime.failure_diagnosis_requested'
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'failure diagnosis event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.failure_diagnosis_result_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.failure_diagnosis_outbox
        WHERE diagnosis_id=NEW.diagnosis_id AND operation='runtime.failure_diagnosis_completed'
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'failure diagnosis result event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER failure_diagnosis_source BEFORE INSERT ON platform_agent.failure_diagnoses
FOR EACH ROW EXECUTE FUNCTION platform_agent.failure_diagnosis_source_guard();
CREATE OR REPLACE TRIGGER failure_diagnosis_change BEFORE UPDATE OR DELETE ON platform_agent.failure_diagnoses
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER failure_diagnosis_truncate BEFORE TRUNCATE ON platform_agent.failure_diagnoses
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS failure_diagnosis_event ON platform_agent.failure_diagnoses;
CREATE CONSTRAINT TRIGGER failure_diagnosis_event AFTER INSERT ON platform_agent.failure_diagnoses
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.failure_diagnosis_request_event_complete();
CREATE OR REPLACE TRIGGER failure_diagnosis_result_source BEFORE INSERT ON platform_agent.failure_diagnosis_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.failure_diagnosis_result_guard();
CREATE OR REPLACE TRIGGER failure_diagnosis_result_change BEFORE UPDATE OR DELETE ON platform_agent.failure_diagnosis_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER failure_diagnosis_result_truncate BEFORE TRUNCATE ON platform_agent.failure_diagnosis_results
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS failure_diagnosis_result_event ON platform_agent.failure_diagnosis_results;
CREATE CONSTRAINT TRIGGER failure_diagnosis_result_event AFTER INSERT ON platform_agent.failure_diagnosis_results
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.failure_diagnosis_result_event_complete();
CREATE OR REPLACE TRIGGER failure_diagnosis_event_source BEFORE INSERT ON platform_agent.failure_diagnosis_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.failure_diagnosis_event_guard();
CREATE OR REPLACE TRIGGER failure_diagnosis_event_change BEFORE UPDATE OR DELETE ON platform_agent.failure_diagnosis_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER failure_diagnosis_event_truncate BEFORE TRUNCATE ON platform_agent.failure_diagnosis_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();

ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation','agent_instruction_repair','routing_failure_diagnosis'));

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$        IF source.environment IS DISTINCT FROM 'TEST' OR source.disabled IS DISTINCT FROM false
            OR source.revision IS DISTINCT FROM NEW.registry_revision$b1$,
$a1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'routing-failure-diagnosis/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'failure-diagnosis-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF source.environment IS DISTINCT FROM 'TEST' OR source.disabled IS DISTINCT FROM false
            OR source.revision IS DISTINCT FROM NEW.registry_revision$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$b2$,
$a2$    IF (NEW.source='routing_failure_diagnosis') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'routing-failure-diagnosis/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$    ELSIF NEW.source='agent_intent' THEN$b3$,
$a3$    ELSIF NEW.source='routing_failure_diagnosis' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_agent.failure_diagnoses g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_agent.failure_diagnosis_results x WHERE x.diagnosis_id=g.id)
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
$b4$                        configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1')$b4$,
$a4$                        configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1','failure-diagnosis-context/1')$a4$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'failure diagnosis guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
