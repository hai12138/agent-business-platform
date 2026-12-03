-- Disposable fixture only. Operational rollback retains dataset analysis call evidence.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_provider_execution.claim WHERE source = 'dataset_analysis')
       OR EXISTS (SELECT 1 FROM platform_dataset.analysis_call) THEN
        RAISE EXCEPTION 'dataset analysis calls retained';
    END IF;
END $downgrade$;
DO $downgrade$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    source := replace(source, E'        IF configuration->>''execution_profile'' IS NOT DISTINCT FROM ''dataset-analysis/1''\n            AND (NEW.payload->>''business_id'' IS NOT NULL OR NEW.attempt_limit<>1\n            OR COALESCE(configuration->>''protocol'','''') NOT IN (''deepseek-chat/1'',''openai-compatible/1'')\n            OR configuration->>''allowed_context'' IS DISTINCT FROM ''dataset-analysis-context/1'') THEN\n            RAISE EXCEPTION ''provider admission source mismatch'' USING ERRCODE=''23514'';\n        END IF;\n', '');
    source := replace(source, E'    IF (NEW.source=''dataset_analysis'') IS DISTINCT FROM\n        (a.payload->''configuration''->>''execution_profile'' IS NOT DISTINCT FROM ''dataset-analysis/1'') THEN\n        RAISE EXCEPTION ''provider workload source mismatch'' USING ERRCODE=''23514'';\n    END IF;\n', '');
    source := regexp_replace(source, E'    ELSIF NEW.source=''dataset_analysis'' THEN.*?(    ELSIF NEW.source=''process_analytics_model'' THEN)', E'\\1', 's');
    source := replace(source, ',''analytics-model-context/1'',''dataset-analysis-context/1'')', ',''analytics-model-context/1'')');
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
        || replace(definition, ', ''dataset_analysis''', '');
END $claim$;
ALTER TABLE platform_dataset.dataset_jobs DROP COLUMN raw_output, DROP COLUMN validation_errors;
DROP TABLE platform_dataset.analysis_call_result;
DROP TABLE platform_dataset.analysis_call;
DROP FUNCTION platform_dataset.immutable_row();
