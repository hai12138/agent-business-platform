-- Disposable fixture only. Operational rollback retains 问数 routing facts.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.routing_case_generations WHERE payload ? 'data_qa_models')
       OR EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_runs WHERE payload ? 'data_qa_models')
       OR EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_runs run,
                  jsonb_array_elements(run.payload->'cases') item WHERE item ? 'expected_data_qa_model_id')
       OR EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_results WHERE payload ? 'selected_data_qa_model_ids')
       OR EXISTS (SELECT 1 FROM platform_agent.routing_case_results r,
                  jsonb_array_elements(r.payload->'positives') item WHERE item ? 'data_qa_model_id')
       OR EXISTS (SELECT 1 FROM platform_dataqa.query_ledger WHERE query_kind = 'routing_evaluation') THEN
        RAISE EXCEPTION '问数 routing facts retained';
    END IF;
END $downgrade$;
DO $guards$
DECLARE r record; source text;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.routing_case_generation_source_guard()', E'    IF COALESCE(NEW.payload->''data_qa_models'',''[]''::jsonb)\n        IS DISTINCT FROM COALESCE(version->''configuration''->''data_qa_models'',''[]''::jsonb) THEN\n        RAISE EXCEPTION ''routing case generation data qa set mismatch'' USING ERRCODE=''23514'';\n    END IF;', ''),
    (2, 'platform_agent.routing_case_result_guard()', E'(jsonb_array_length(generation.payload->''capabilities'')\n            +COALESCE(jsonb_array_length(generation.payload->''data_qa_models''),0))', 'jsonb_array_length(generation.payload->''capabilities'')'),
    (3, 'platform_agent.routing_case_result_guard()', E'\n                AND NOT (item->>''data_qa_model_id'' IS NOT NULL\n                    AND COALESCE(generation.payload->''data_qa_models'',''[]''::jsonb)\n                        @> jsonb_build_array(item->>''data_qa_model_id''))', ''),
    (4, 'platform_agent.routing_evaluation_run_source_guard()', E'    IF COALESCE(NEW.payload->''data_qa_models'',''[]''::jsonb)\n        IS DISTINCT FROM COALESCE(version->''configuration''->''data_qa_models'',''[]''::jsonb) THEN\n        RAISE EXCEPTION ''routing evaluation data qa set mismatch'' USING ERRCODE=''23514'';\n    END IF;\n    IF EXISTS (\n        SELECT 1 FROM jsonb_array_elements(NEW.payload->''cases'') item\n        WHERE item->>''expected_data_qa_model_id'' IS NOT NULL\n        AND (item->>''expected_publication_id'' IS NOT NULL\n            OR NOT (COALESCE(NEW.payload->''data_qa_models'',''[]''::jsonb)\n                @> jsonb_build_array(item->>''expected_data_qa_model_id'')))) THEN\n        RAISE EXCEPTION ''routing evaluation expected data qa model invalid'' USING ERRCODE=''23514'';\n    END IF;\n', '')
    ) AS t(n, fn, added, restored) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.added) = 0 THEN CONTINUE; END IF;
        IF r.restored = '' THEN
            source := replace(source, r.added, '');
        ELSE
            source := replace(source, r.added, r.restored);
        END IF;
        EXECUTE source;
    END LOOP;
END $guards$;
ALTER TABLE platform_dataqa.query_ledger DROP CONSTRAINT query_ledger_query_kind_check;
ALTER TABLE platform_dataqa.query_ledger ADD CONSTRAINT query_ledger_query_kind_check CHECK (query_kind IN ('query', 'explore'));
ALTER TABLE platform_agent.routing_case_generations DROP CONSTRAINT routing_case_generation_payload_check;
ALTER TABLE platform_agent.routing_case_generations ADD CONSTRAINT routing_case_generation_payload_check CHECK (((payload->>'id')::uuid=id AND (payload->>'configuration_id')::uuid=configuration_id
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
    AND jsonb_typeof(payload->'model')='object') IS TRUE);
