-- Disposable fixture only. Operational rollback retains routing case generation evidence.
-- Restores the claim source constraint and the exact source_guard text before the 5d-2 anchors.
DO $downgrade$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    source := replace(source, E'        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''routing-case-generation/1''\n            AND (NEW.payload->>''business_id'' IS NOT NULL OR NEW.attempt_limit<>1\n            OR COALESCE(configuration->>''protocol'','''') NOT IN (''deepseek-chat/1'',''openai-compatible/1'')\n            OR configuration->>''allowed_context'' IS DISTINCT FROM ''routing-case-context/1'') THEN\n            RAISE EXCEPTION ''provider admission source mismatch'' USING ERRCODE=''23514'';\n        END IF;\n', '');
    source := replace(source, E'    IF (NEW.source=''routing_case_generation'') IS DISTINCT FROM\n        (a.payload->''configuration''->>''execution_profile'' IS NOT DISTINCT FROM ''routing-case-generation/1'') THEN\n        RAISE EXCEPTION ''provider workload source mismatch'' USING ERRCODE=''23514'';\n    END IF;\n', '');
    source := regexp_replace(source, E'    ELSIF NEW.source=''routing_case_generation'' THEN.*?(    ELSIF NEW.source=''agent_intent'' THEN)', E'\\1', 's');
    source := replace(source, '''agent-context/1'',''analyst-context/1'',''routing-case-context/1''', '''agent-context/1'',''analyst-context/1''');
    EXECUTE source;
END $downgrade$;
ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent'));
DROP TABLE IF EXISTS platform_agent.routing_case_outbox;
DROP TABLE IF EXISTS platform_agent.routing_case_results;
DROP TABLE IF EXISTS platform_agent.routing_case_generations;
DROP FUNCTION IF EXISTS platform_agent.routing_case_result_event_complete();
DROP FUNCTION IF EXISTS platform_agent.routing_case_generation_event_complete();
DROP FUNCTION IF EXISTS platform_agent.routing_case_event_guard();
DROP FUNCTION IF EXISTS platform_agent.routing_case_result_guard();
DROP FUNCTION IF EXISTS platform_agent.routing_case_generation_source_guard();
