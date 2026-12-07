-- Provider protocol 'dashscope-compatible/1' (阿里百炼 embedding probes): the tariff admission and the
-- receipt tariff check of platform_provider_execution.source_guard. Installed by hand on the reference
-- installation (.local dashscope-connection-probe-source-guard.sql); brought into the ordered chain.
-- The generic wire seam keeps its established rule (a receipt must equal the reserved cost).
DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$        ELSIF configuration->>'protocol'='openai-compatible/1' THEN
            price:=configuration->'openai_compatible';$b1$,
$a1$        ELSIF configuration->>'protocol'='dashscope-compatible/1' THEN
            price:=configuration->'embedding';
            IF (configuration->>'allowed_context'='embedding-probe/1'
                AND configuration->>'execution_profile' IS NULL
                AND (configuration->'deepseek' IS NULL OR configuration->'deepseek'='null'::jsonb)
                AND NEW.payload->>'business_id' IS NULL
                AND NEW.payload->>'provider_name'='阿里百炼'
                AND source.configuration->>'type' IN ('Chat','Embedding','Vision','Reranker')
                AND configuration->>'endpoint' IN (
                    'https://dashscope.aliyuncs.com/compatible-mode/v1',
                    'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',
                    'https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings',
                    'https://dashscope.aliyuncs.com/compatible-mode/v1/reranks')
                AND jsonb_typeof(price)='object'
                AND price ?& ARRAY['input_minor_units_per_million','price_reference','price_valid_until']
                AND price-ARRAY['input_minor_units_per_million','price_reference','price_valid_until','dimensions']='{}'::jsonb
                AND jsonb_typeof(price->'input_minor_units_per_million')='number'
                AND price->>'input_minor_units_per_million' ~ '^[0-9]+$'
                AND (price->>'input_minor_units_per_million')::bigint BETWEEN 1 AND 1000000000
                AND (price->'price_reference'->>'resource_id')::uuid IS NOT NULL
                AND length(price->'price_reference'->>'version') BETWEEN 1 AND 200
                AND lower(price->'price_reference'->>'version') NOT IN ('latest','current')
                AND price->'price_reference'->>'version' !~ '[*?]'
                AND (price->>'price_valid_until')::timestamptz>clock_timestamp()
                AND (NOT (price ? 'dimensions') OR (
                    jsonb_typeof(price->'dimensions')='number'
                    AND price->>'dimensions' ~ '^[0-9]+$'
                    AND (price->>'dimensions')::bigint BETWEEN 1 AND 65536))) IS NOT TRUE THEN
                RAISE EXCEPTION 'provider protocol unqualified' USING ERRCODE='23514';
            END IF;
        ELSIF configuration->>'protocol'='openai-compatible/1' THEN
            price:=configuration->'openai_compatible';$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$            ELSIF configuration->>'protocol'='openai-compatible/1' THEN
                price:=configuration->'openai_compatible';$b2$,
$a2$            ELSIF configuration->>'protocol'='dashscope-compatible/1' THEN
                IF (NEW.evidence_kind='real_provider'
                    AND NEW.cost_minor_units IS NOT DISTINCT FROM c.reserved_minor_units
                    AND NEW.input_tokens BETWEEN 1 AND 1048576
                    AND NEW.output_tokens BETWEEN 0 AND 1048576) IS NOT TRUE THEN
                    RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                END IF;
            ELSIF configuration->>'protocol'='openai-compatible/1' THEN
                price:=configuration->'openai_compatible';$a2$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'provider guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
