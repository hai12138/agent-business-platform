-- CR-PLATFORM-SIMPLIFY-001 A9/3b fix: provider admission/claim guards for shared credentials
-- and the generic OpenAI-compatible protocol.
-- A9 made the credential owner an immutable custodian that is not the requester, but the
-- Analyst guards still required business/turn owner = custodian, and the admission guard
-- only qualified deepseek-chat/1 for Agents and carried no openai-compatible/1 block.
-- Surgical function upgrade (same technique as proposals/model_policy_exact_execution):
-- every other statement, including locally installed protocol extensions, is untouched.
-- No row/table is created, rewritten or removed. Caller owns backup and transaction.
DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$                ON d.business_id=b.id WHERE b.id=(NEW.payload->>'business_id')::uuid
                AND b.owner_id=NEW.owner_id AND d.revision=(NEW.payload->>'business_revision')::bigint$b1$,
$a1$                ON d.business_id=b.id WHERE b.id=(NEW.payload->>'business_id')::uuid
                AND d.revision=(NEW.payload->>'business_revision')::bigint$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$            OR configuration->>'protocol' IS DISTINCT FROM 'deepseek-chat/1'
            OR configuration->>'allowed_context' IS DISTINCT FROM 'agent-context/1') THEN$b2$,
$a2$            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'agent-context/1') THEN$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$        ELSIF (configuration->>'protocol'='s5-structured-json/1'$b3$,
$a3$        ELSIF configuration->>'protocol'='openai-compatible/1' THEN
            price:=configuration->'openai_compatible';
            IF (jsonb_typeof(price)='object'
                AND price ?& ARRAY['model_type','model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until','json_mode']
                AND price-ARRAY['model_type','model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until','json_mode']='{}'::jsonb
                AND (configuration->'deepseek' IS NULL OR configuration->'deepseek'='null'::jsonb)
                AND configuration->'embedding' IS NULL
                AND price->>'model_type' IN ('Chat','Embedding','Reranker')
                AND source.configuration->>'type'=price->>'model_type'
                AND price->>'model'=NEW.payload->>'model_name' AND length(price->>'model') BETWEEN 1 AND 200
                AND price->>'model' ~ '^[A-Za-z0-9][A-Za-z0-9._/-]*$'
                AND (configuration->>'endpoint' ~ '^https://[^/?#@[:space:][:cntrl:]]+(/[^?#[:space:][:cntrl:]]*)?$'
                    OR configuration->>'endpoint' ~ '^http://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]{1,5})?(/[^?#[:space:][:cntrl:]]*)?$')
                AND CASE
                    WHEN substring(configuration->>'endpoint' from '^https?://(?:\[[0-9A-Fa-f:.]+\]|[^/:?#@\[\]]+):([0-9]+)(?:/|$)') IS NULL THEN true
                    WHEN length(substring(configuration->>'endpoint' from '^https?://(?:\[[0-9A-Fa-f:.]+\]|[^/:?#@\[\]]+):([0-9]+)(?:/|$)'))>5 THEN false
                    ELSE substring(configuration->>'endpoint' from '^https?://(?:\[[0-9A-Fa-f:.]+\]|[^/:?#@\[\]]+):([0-9]+)(?:/|$)')::integer BETWEEN 1 AND 65535
                    END
                AND jsonb_typeof(price->'input_minor_units_per_million')='number'
                AND price->>'input_minor_units_per_million' ~ '^[0-9]+$'
                AND (price->>'input_minor_units_per_million')::bigint BETWEEN 1 AND 1000000000
                AND jsonb_typeof(price->'json_mode')='boolean'
                AND (price->'price_reference'->>'resource_id')::uuid IS NOT NULL
                AND length(price->'price_reference'->>'version') BETWEEN 1 AND 200
                AND lower(price->'price_reference'->>'version') NOT IN ('latest','current')
                AND price->'price_reference'->>'version' !~ '[*?]'
                AND (price->>'price_valid_until')::timestamptz>clock_timestamp()
                AND CASE price->>'model_type'
                    WHEN 'Chat' THEN
                        configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1')
                        AND jsonb_typeof(price->'max_tokens')='number' AND price->>'max_tokens' ~ '^[0-9]+$'
                        AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216
                        AND jsonb_typeof(price->'output_minor_units_per_million')='number'
                        AND price->>'output_minor_units_per_million' ~ '^[0-9]+$'
                        AND (price->>'output_minor_units_per_million')::bigint BETWEEN 1 AND 1000000000
                    ELSE
                        configuration->>'allowed_context'='embedding-probe/1'
                        AND configuration->>'execution_profile' IS NULL
                        AND NEW.payload->>'business_id' IS NULL
                        AND price->'max_tokens'='null'::jsonb
                        AND price->'output_minor_units_per_million'='null'::jsonb
                        AND price->'json_mode'='true'::jsonb
                    END) IS NOT TRUE THEN
                RAISE EXCEPTION 'provider protocol unqualified' USING ERRCODE='23514';
            END IF;
        ELSIF (configuration->>'protocol'='s5-structured-json/1'$a3$),
    (4, 'platform_provider_execution.source_guard()',
$b4$            ELSIF NEW.evidence_kind IS DISTINCT FROM 'synthetic_transport'$b4$,
$a4$            ELSIF configuration->>'protocol'='openai-compatible/1' THEN
                price:=configuration->'openai_compatible';
                IF price->>'model_type'='Chat' THEN
                    computed:=(NEW.input_tokens*(price->>'input_minor_units_per_million')::bigint
                        +NEW.output_tokens*(price->>'output_minor_units_per_million')::bigint
                        +999999)/1000000;
                    IF (NEW.cost_minor_units=computed
                        AND NEW.input_tokens<=1048576
                        AND NEW.output_tokens<=(price->>'max_tokens')::bigint) IS NOT TRUE THEN
                        RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                    END IF;
                ELSIF (NEW.evidence_kind='real_provider'
                    AND NEW.cost_minor_units IS NOT DISTINCT FROM c.reserved_minor_units
                    AND NEW.input_tokens BETWEEN 1 AND 1048576
                    AND NEW.output_tokens BETWEEN 0 AND 1048576) IS NOT TRUE THEN
                    RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                END IF;
            ELSIF NEW.evidence_kind IS DISTINCT FROM 'synthetic_transport'$a4$),
    (5, 'platform_provider_execution.source_guard()',
$b5$            WHERE t.payload->'job'->>'id'=NEW.source_id::text AND t.owner_id=NEW.owner_id$b5$,
$a5$            WHERE t.payload->'job'->>'id'=NEW.source_id::text
            AND t.owner_id=COALESCE(NEW.requested_by,NEW.owner_id)$a5$),
    (6, 'platform_provider_execution.analyst_binding_guard()',
$b6$        AND t.owner_id=NEW.owner_id AND t.business_id=NEW.business_id$b6$,
$a6$        AND t.owner_id=COALESCE(NEW.requested_by,NEW.owner_id) AND t.business_id=NEW.business_id$a6$),
    (7, 'platform_business.analyst_provider_turn_guard()',
$b7$    IF (a.owner_id=NEW.owner_id AND (a.payload->>'business_id')::uuid=NEW.business_id$b7$,
$a7$    IF ((a.payload->>'business_id')::uuid=NEW.business_id$a7$),
    (8, 'platform_business.analyst_provider_turn_guard()',
$b8$        AND q.admission_id=a.id AND q.owner_id=NEW.owner_id AND q.business_id=NEW.business_id$b8$,
$a8$        AND q.admission_id=a.id AND q.owner_id=a.owner_id
        AND COALESCE(q.requested_by,q.owner_id)=NEW.owner_id AND q.business_id=NEW.business_id$a8$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'admission guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
