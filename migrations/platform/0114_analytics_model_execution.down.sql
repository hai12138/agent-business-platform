-- Disposable fixture only. Operational rollback retains analytics model call evidence.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_provider_execution.claim WHERE source = 'process_analytics_model')
       OR EXISTS (SELECT 1 FROM platform_process_analytics.model_call) THEN
        RAISE EXCEPTION 'analytics model calls retained';
    END IF;
END $downgrade$;
DO $downgrade$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    source := replace(source, E'        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''analytics-model/1''\n            AND (NEW.payload->>''business_id'' IS NOT NULL OR NEW.attempt_limit<>1\n            OR COALESCE(configuration->>''protocol'','''') NOT IN (''deepseek-chat/1'',''openai-compatible/1'')\n            OR configuration->>''allowed_context'' IS DISTINCT FROM ''analytics-model-context/1'') THEN\n            RAISE EXCEPTION ''provider admission source mismatch'' USING ERRCODE=''23514'';\n        END IF;\n', '');
    source := replace(source, E'    IF (NEW.source=''process_analytics_model'') IS DISTINCT FROM\n        (a.payload->''configuration''->>''execution_profile'' IS NOT DISTINCT FROM ''analytics-model/1'') THEN\n        RAISE EXCEPTION ''provider workload source mismatch'' USING ERRCODE=''23514'';\n    END IF;\n', '');
    source := regexp_replace(source, E'    ELSIF NEW.source=''process_analytics_model'' THEN.*?(    ELSIF NEW.source=''routing_failure_diagnosis'' THEN)', E'\\1', 's');
    source := replace(source, ',''agent-session-context/1'',''analytics-model-context/1'')', ',''agent-session-context/1'')');
    EXECUTE source;
END $downgrade$;
ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation','agent_instruction_repair','routing_failure_diagnosis','agent_session_step'));
ALTER TABLE platform_process_analytics.evaluation_run DROP COLUMN heartbeat_at;
DROP TABLE platform_process_analytics.model_call_result;
DROP TABLE platform_process_analytics.model_call;
