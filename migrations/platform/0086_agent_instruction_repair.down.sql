-- Disposable fixture only. Operational rollback retains instruction repair evidence.
-- Restores the claim source constraint and the exact source_guard text before the 5f-2 anchors.
DO $downgrade$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    source := replace(source, E'        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''agent-instruction-repair/1''\n            AND (NEW.payload->>''business_id'' IS NOT NULL OR NEW.attempt_limit<>1\n            OR COALESCE(configuration->>''protocol'','''') NOT IN (''deepseek-chat/1'',''openai-compatible/1'')\n            OR configuration->>''allowed_context'' IS DISTINCT FROM ''instruction-repair-context/1'') THEN\n            RAISE EXCEPTION ''provider admission source mismatch'' USING ERRCODE=''23514'';\n        END IF;\n', '');
    source := replace(source, E'    IF (NEW.source=''agent_instruction_repair'') IS DISTINCT FROM\n        (a.payload->''configuration''->>''execution_profile'' IS NOT DISTINCT FROM ''agent-instruction-repair/1'') THEN\n        RAISE EXCEPTION ''provider workload source mismatch'' USING ERRCODE=''23514'';\n    END IF;\n', '');
    source := regexp_replace(source, E'    ELSIF NEW.source=''agent_instruction_repair'' THEN.*?(    ELSIF NEW.source=''agent_intent'' THEN)', E'\\1', 's');
    source := replace(source, '''agent-context/1'',''analyst-context/1'',''routing-case-context/1'',''instruction-repair-context/1''', '''agent-context/1'',''analyst-context/1'',''routing-case-context/1''');
    EXECUTE source;
END $downgrade$;
ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation'));
DROP TABLE IF EXISTS platform_agent.instruction_repair_outbox;
DROP TABLE IF EXISTS platform_agent.instruction_repair_results;
DROP TABLE IF EXISTS platform_agent.instruction_repairs;
DROP FUNCTION IF EXISTS platform_agent.instruction_repair_result_event_complete();
DROP FUNCTION IF EXISTS platform_agent.instruction_repair_request_event_complete();
DROP FUNCTION IF EXISTS platform_agent.instruction_repair_event_guard();
DROP FUNCTION IF EXISTS platform_agent.instruction_repair_result_guard();
DROP FUNCTION IF EXISTS platform_agent.instruction_repair_source_guard();
