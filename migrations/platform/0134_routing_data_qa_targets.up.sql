-- Routing cases for 问数 capabilities: a routing case, run, result and generation may target a
-- 问数 model (payload keys `expected_data_qa_model_id`, `data_qa_models`, `selected_data_qa_model_ids`,
-- `data_qa_model_id`) besides a business capability; an agent with only 问数 models may be evaluated
-- and generated for. Existing rows keep their shape; 问数 queries of routing-evaluation turns are
-- marked `routing_evaluation` in the 问数 query ledger. Append-only tables and hashes are untouched.
DO $constraints$
DECLARE c record;
BEGIN
    FOR c IN SELECT conname FROM pg_constraint
             WHERE contype = 'c' AND conrelid = 'platform_agent.routing_case_generations'::regclass
               AND pg_get_constraintdef(oid) LIKE '%positives_per_capability%'
    LOOP
        EXECUTE format('ALTER TABLE platform_agent.routing_case_generations DROP CONSTRAINT %I', c.conname);
    END LOOP;
    FOR c IN SELECT conname FROM pg_constraint
             WHERE contype = 'c' AND conrelid = 'platform_dataqa.query_ledger'::regclass
               AND pg_get_constraintdef(oid) LIKE '%query_kind = ANY%'
    LOOP
        EXECUTE format('ALTER TABLE platform_dataqa.query_ledger DROP CONSTRAINT %I', c.conname);
    END LOOP;
END $constraints$;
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
    AND jsonb_typeof(payload->'capabilities')='array'
    AND (payload->'data_qa_models' IS NULL OR jsonb_typeof(payload->'data_qa_models')='array')
    AND jsonb_array_length(payload->'capabilities')+COALESCE(jsonb_array_length(payload->'data_qa_models'),0) BETWEEN 1 AND 50
    AND (jsonb_array_length(payload->'capabilities')+COALESCE(jsonb_array_length(payload->'data_qa_models'),0))
        *(payload->>'positives_per_capability')::integer+(payload->>'negative_count')::integer<=50
    AND jsonb_typeof(payload->'model')='object') IS TRUE);
ALTER TABLE platform_dataqa.query_ledger ADD CONSTRAINT query_ledger_query_kind_check
    CHECK (query_kind IN ('query', 'explore', 'routing_evaluation'));

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.routing_case_generation_source_guard()',
$b1$    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'routing case generation capability set mismatch' USING ERRCODE='23514';
    END IF;$b1$,
$a1$    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'routing case generation capability set mismatch' USING ERRCODE='23514';
    END IF;
    IF COALESCE(NEW.payload->'data_qa_models','[]'::jsonb)
        IS DISTINCT FROM COALESCE(version->'configuration'->'data_qa_models','[]'::jsonb) THEN
        RAISE EXCEPTION 'routing case generation data qa set mismatch' USING ERRCODE='23514';
    END IF;$a1$),
    (2, 'platform_agent.routing_case_result_guard()',
$b2$        expected:=jsonb_array_length(generation.payload->'capabilities')$b2$,
$a2$        expected:=(jsonb_array_length(generation.payload->'capabilities')
            +COALESCE(jsonb_array_length(generation.payload->'data_qa_models'),0))$a2$),
    (3, 'platform_agent.routing_case_result_guard()',
$b3$                    WHERE capability->>'publication_id'=item->>'publication_id')) THEN$b3$,
$a3$                    WHERE capability->>'publication_id'=item->>'publication_id')
                AND NOT (item->>'data_qa_model_id' IS NOT NULL
                    AND COALESCE(generation.payload->'data_qa_models','[]'::jsonb)
                        @> jsonb_build_array(item->>'data_qa_model_id'))) THEN$a3$),
    (4, 'platform_agent.routing_evaluation_run_source_guard()',
$b4$    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(NEW.payload->'cases') item
        WHERE item->>'expected_publication_id' IS NOT NULL$b4$,
$a4$    IF COALESCE(NEW.payload->'data_qa_models','[]'::jsonb)
        IS DISTINCT FROM COALESCE(version->'configuration'->'data_qa_models','[]'::jsonb) THEN
        RAISE EXCEPTION 'routing evaluation data qa set mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(NEW.payload->'cases') item
        WHERE item->>'expected_data_qa_model_id' IS NOT NULL
        AND (item->>'expected_publication_id' IS NOT NULL
            OR NOT (COALESCE(NEW.payload->'data_qa_models','[]'::jsonb)
                @> jsonb_build_array(item->>'expected_data_qa_model_id')))) THEN
        RAISE EXCEPTION 'routing evaluation expected data qa model invalid' USING ERRCODE='23514';
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(NEW.payload->'cases') item
        WHERE item->>'expected_publication_id' IS NOT NULL$a4$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'routing guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
