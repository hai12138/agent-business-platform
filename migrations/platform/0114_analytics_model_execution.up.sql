-- Stage C2b: the analytics-model/1 provider execution profile. Two request tables (one row per
-- bounded model call), the 'process_analytics_model' provider claim source with its guard
-- branches, and a heartbeat for evaluation runs. The existing guard text is extended at four
-- anchors, each of which must match exactly once.
CREATE TABLE platform_process_analytics.model_call (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('choose', 'draft')),
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    run_id uuid NULL REFERENCES platform_process_analytics.evaluation_run (id),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX model_call_run_idx ON platform_process_analytics.model_call (run_id);

CREATE TABLE platform_process_analytics.model_call_result (
    call_id uuid PRIMARY KEY REFERENCES platform_process_analytics.model_call (id),
    error_code text NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER model_call_immutable
    BEFORE UPDATE OR DELETE ON platform_process_analytics.model_call
    FOR EACH ROW EXECUTE FUNCTION platform_process_analytics.immutable_row();
CREATE TRIGGER model_call_result_immutable
    BEFORE UPDATE OR DELETE ON platform_process_analytics.model_call_result
    FOR EACH ROW EXECUTE FUNCTION platform_process_analytics.immutable_row();

ALTER TABLE platform_process_analytics.evaluation_run ADD COLUMN heartbeat_at timestamptz NULL;

ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation','agent_instruction_repair','routing_failure_diagnosis','agent_session_step','process_analytics_model'));

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'routing-failure-diagnosis/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1$b1$,
$a1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'analytics-model-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'routing-failure-diagnosis/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$    IF (NEW.source='routing_failure_diagnosis') IS DISTINCT FROM$b2$,
$a2$    IF (NEW.source='process_analytics_model') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='routing_failure_diagnosis') IS DISTINCT FROM$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$    ELSIF NEW.source='routing_failure_diagnosis' THEN$b3$,
$a3$    ELSIF NEW.source='process_analytics_model' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_process_analytics.model_call g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_process_analytics.model_call_result x WHERE x.call_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='routing_failure_diagnosis' THEN$a3$),
    (4, 'platform_provider_execution.source_guard()',
$b4$'failure-diagnosis-context/1','agent-session-context/1')$b4$,
$a4$'failure-diagnosis-context/1','agent-session-context/1','analytics-model-context/1')$a4$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'analytics model guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
