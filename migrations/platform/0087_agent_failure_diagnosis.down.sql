-- Disposable fixture only. Operational rollback retains failure diagnosis evidence.
-- Restores the claim source constraint and the exact source_guard text before the 5g anchors.
DO $downgrade$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    source := replace(source, E'        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''routing-failure-diagnosis/1''\n            AND (NEW.payload->>''business_id'' IS NOT NULL OR NEW.attempt_limit<>1\n            OR COALESCE(configuration->>''protocol'','''') NOT IN (''deepseek-chat/1'',''openai-compatible/1'')\n            OR configuration->>''allowed_context'' IS DISTINCT FROM ''failure-diagnosis-context/1'') THEN\n            RAISE EXCEPTION ''provider admission source mismatch'' USING ERRCODE=''23514'';\n        END IF;\n', '');
    source := replace(source, E'    IF (NEW.source=''routing_failure_diagnosis'') IS DISTINCT FROM\n        (a.payload->''configuration''->>''execution_profile'' IS NOT DISTINCT FROM ''routing-failure-diagnosis/1'') THEN\n        RAISE EXCEPTION ''provider workload source mismatch'' USING ERRCODE=''23514'';\n    END IF;\n', '');
    source := regexp_replace(source, E'    ELSIF NEW.source=''routing_failure_diagnosis'' THEN.*?(    ELSIF NEW.source=''agent_intent'' THEN)', E'\\1', 's');
    source := replace(source, '''agent-context/1'',''analyst-context/1'',''routing-case-context/1'',''instruction-repair-context/1'',''failure-diagnosis-context/1''', '''agent-context/1'',''analyst-context/1'',''routing-case-context/1'',''instruction-repair-context/1''');
    EXECUTE source;
END $downgrade$;
ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation','agent_instruction_repair'));
DROP TABLE IF EXISTS platform_agent.failure_diagnosis_outbox;
DROP TABLE IF EXISTS platform_agent.failure_diagnosis_results;
DROP TABLE IF EXISTS platform_agent.failure_diagnoses;
DROP FUNCTION IF EXISTS platform_agent.failure_diagnosis_result_event_complete();
DROP FUNCTION IF EXISTS platform_agent.failure_diagnosis_request_event_complete();
DROP FUNCTION IF EXISTS platform_agent.failure_diagnosis_event_guard();
DROP FUNCTION IF EXISTS platform_agent.failure_diagnosis_result_guard();
DROP FUNCTION IF EXISTS platform_agent.failure_diagnosis_source_guard();
