-- Disposable fixture only. Operational rollback retains 问数 model call evidence.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_provider_execution.claim WHERE source = 'dataqa_model')
       OR EXISTS (SELECT 1 FROM platform_dataqa.model_call)
       OR EXISTS (SELECT 1 FROM platform_dataqa.evaluation_run)
       OR EXISTS (SELECT 1 FROM platform_dataqa.draft_request) THEN
        RAISE EXCEPTION 'dataqa model calls, drafts or evaluation runs retained';
    END IF;
END $downgrade$;
DO $downgrade$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    source := regexp_replace(source, E'        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''dataqa-model/1''.*?(        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''analytics-model/1'')', E'\\1', 's');
    source := regexp_replace(source, E'    IF \\(NEW.source=''dataqa_model''\\) IS DISTINCT FROM.*?(    IF \\(NEW.source=''process_analytics_model''\\) IS DISTINCT FROM)', E'\\1', 's');
    source := regexp_replace(source, E'    ELSIF NEW.source=''dataqa_model'' THEN.*?(    ELSIF NEW.source=''process_analytics_model'' THEN)', E'\\1', 's');
    source := replace(source, ',''dataset-analysis-context/1'',''dataqa-model-context/1'')', ',''dataset-analysis-context/1'')');
    EXECUTE source;
END $downgrade$;
DO $claim$
DECLARE definition text;
BEGIN
    SELECT pg_get_constraintdef(c.oid) INTO definition FROM pg_constraint c
    WHERE c.conname = 'claim_source_check'
      AND c.conrelid = 'platform_provider_execution.claim'::regclass;
    ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
    EXECUTE 'ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check '
        || replace(definition, ', ''dataqa_model''', '');
END $claim$;
DROP TABLE platform_dataqa.model_call_result;
DROP TABLE platform_dataqa.model_call;
DROP TABLE platform_dataqa.evaluation_case;
DROP TABLE platform_dataqa.evaluation_run;
DROP TABLE platform_dataqa.draft_request;
