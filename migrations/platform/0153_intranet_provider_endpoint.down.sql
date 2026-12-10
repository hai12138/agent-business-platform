-- Restores the loopback-only http endpoint rule (0082).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_provider_execution.admission
               WHERE payload->'configuration'->>'endpoint' ~ '^http://'
                 AND payload->'configuration'->>'endpoint' !~ '^http://(localhost|127\.0\.0\.1|\[::1\])') THEN
        RAISE EXCEPTION 'intranet http admissions exist';
    END IF;
END $$;
CREATE OR REPLACE FUNCTION platform_provider_execution.source_guard()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
DECLARE a record; c record; source record; spent bigint; attempts bigint; configuration jsonb;
    price jsonb; computed bigint; destination text; matched boolean;
    egress_count integer:=0; platform_allow boolean:=false; business_allow boolean:=false;
    agent boolean; expected_pool text; expected_task text; expected_scope text;
    expected_binding text;
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'provider isolation unsupported' USING ERRCODE='23514';
    END IF;
    IF TG_TABLE_NAME='admission' THEN
        SELECT v.configuration,r.environment,r.disabled,r.revision INTO source
            FROM platform_model_governance.registry r
            JOIN platform_model_governance.registry_revision v
            ON v.aggregate_id=r.id AND v.revision=r.revision WHERE r.id=NEW.registry_id;
        configuration := NEW.payload->'configuration';
        agent := COALESCE(configuration->>'execution_profile','') IN ('agent-intent-classification/1','agent-session/1');
        expected_pool := CASE WHEN agent THEN 'agent_runtime' ELSE 'platform_ai' END;
        expected_task := CASE WHEN agent THEN 'intent_classification' ELSE 'business_modeling' END;
        expected_scope := CASE WHEN agent THEN 'agent' ELSE 'platform' END;
        expected_binding := CASE WHEN agent THEN 'fast' ELSE 'business_modeling' END;
        IF agent AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM CASE WHEN configuration->>'execution_profile'='agent-session/1'
                THEN 'agent-session-context/1' ELSE 'agent-context/1' END) THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'routing-case-generation/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'routing-case-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'agent-instruction-repair/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'instruction-repair-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'dataset-analysis/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'dataset-analysis-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'dataqa-model/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'dataqa-model-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'analytics-model-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'routing-failure-diagnosis/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'failure-diagnosis-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF source.environment IS DISTINCT FROM 'TEST' OR source.disabled IS DISTINCT FROM false
            OR source.revision IS DISTINCT FROM NEW.registry_revision
            OR source.configuration->>'endpoint' IS DISTINCT FROM configuration->>'endpoint'
            OR source.configuration->>'provider' IS DISTINCT FROM NEW.payload->>'provider_name'
            OR source.configuration->>'model_id' IS DISTINCT FROM NEW.payload->>'model_name'
            OR NEW.expires_at<=clock_timestamp()
            OR configuration->'evidence'->>'pool' IS DISTINCT FROM expected_pool
            OR configuration->'evidence'->>'task' IS DISTINCT FROM expected_task
            OR configuration->'evidence'->>'environment' IS DISTINCT FROM 'TEST'
            OR configuration->'evidence'->>'egress_classification' IS DISTINCT FROM 'Public'
            OR configuration->'evidence'->'model' IS DISTINCT FROM
                jsonb_build_object('resource_id',NEW.registry_id,'version',NEW.registry_revision::text)
            OR configuration->'evidence'->'policy' IS DISTINCT FROM
                jsonb_build_object('resource_id',NEW.policy_id,'version',NEW.policy_revision::text)
            OR configuration->'evidence'->'credential_reference' IS DISTINCT FROM
                jsonb_build_object('resource_id',NEW.generation,'version','1')
            OR configuration->'evidence'->'approval' IS DISTINCT FROM
                jsonb_build_object('resource_id',NEW.id,'version','1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF ((NEW.payload->>'business_id' IS NULL)=(NEW.payload->>'business_revision' IS NULL)
            AND (NEW.payload->>'business_id' IS NULL)=(NEW.payload->>'approved_context_hash' IS NULL)) IS NOT TRUE
            OR (NEW.payload->>'business_id' IS NOT NULL AND NOT EXISTS (
                SELECT FROM platform_business.businesses b JOIN platform_business.drafts d
                ON d.business_id=b.id WHERE b.id=(NEW.payload->>'business_id')::uuid
                AND d.revision=(NEW.payload->>'business_revision')::bigint
                AND NEW.payload->>'approved_context_hash' ~ '^[a-f0-9]{64}$')) THEN
            RAISE EXCEPTION 'provider business admission mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'protocol'='deepseek-chat/1' THEN
            price:=configuration->'deepseek';
            IF (jsonb_typeof(price)='object'
                AND price ?& ARRAY['model','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']
                AND price-ARRAY['model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']='{}'::jsonb
                AND price->>'model'=NEW.payload->>'model_name' AND length(price->>'model') BETWEEN 1 AND 200
                AND configuration->>'endpoint'='https://api.deepseek.com/chat/completions'
                AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb OR (jsonb_typeof(price->'max_tokens')='number'
                    AND price->>'max_tokens' ~ '^[0-9]+$' AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216))
                AND jsonb_typeof(price->'input_minor_units_per_million')='number'
                AND price->>'input_minor_units_per_million' ~ '^[0-9]+$'
                AND (price->>'input_minor_units_per_million')::bigint BETWEEN 1 AND 1000000000
                AND jsonb_typeof(price->'output_minor_units_per_million')='number'
                AND price->>'output_minor_units_per_million' ~ '^[0-9]+$'
                AND (price->>'output_minor_units_per_million')::bigint BETWEEN 1 AND 1000000000
                AND (price->'price_reference'->>'resource_id')::uuid IS NOT NULL
                AND length(price->'price_reference'->>'version') BETWEEN 1 AND 200
                AND lower(price->'price_reference'->>'version') NOT IN ('latest','current')
                AND price->'price_reference'->>'version' !~ '[*?]'
                AND (price->>'price_valid_until')::timestamptz>clock_timestamp()) IS NOT TRUE THEN
                RAISE EXCEPTION 'provider tariff unqualified' USING ERRCODE='23514';
            END IF;
        ELSIF configuration->>'protocol'='dashscope-compatible/1' THEN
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
            price:=configuration->'openai_compatible';
            IF (jsonb_typeof(price)='object'
                AND price ?& ARRAY['model_type','model','input_minor_units_per_million',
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
                        configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1','failure-diagnosis-context/1','agent-session-context/1','analytics-model-context/1','dataset-analysis-context/1','dataqa-model-context/1')
                        AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb OR (jsonb_typeof(price->'max_tokens')='number'
                            AND price->>'max_tokens' ~ '^[0-9]+$' AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216))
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
        ELSIF (configuration->>'protocol'='s5-structured-json/1'
            AND configuration->'deepseek'='null'::jsonb) IS NOT TRUE THEN
            RAISE EXCEPTION 'provider protocol unqualified' USING ERRCODE='23514';
        END IF;
        SELECT v.configuration,v.revision,p.disabled,p.environment INTO source
            FROM platform_provider_execution.current_policy p
            JOIN platform_provider_execution.policy_revision v
            ON v.aggregate_id=p.id AND v.revision=CASE WHEN agent THEN NEW.policy_revision
                ELSE p.revision END WHERE p.id=NEW.policy_id; -- l03-exact-agent-policy
        IF source.revision IS DISTINCT FROM NEW.policy_revision OR source.disabled IS DISTINCT FROM false
            OR source.environment IS DISTINCT FROM 'TEST'
            OR source.configuration->>'pool' IS DISTINCT FROM expected_pool
            OR source.configuration->>'scope' IS DISTINCT FROM expected_scope
            OR source.configuration->'bindings'->expected_binding IS DISTINCT FROM
                jsonb_build_object('resource_id',NEW.registry_id,'version',NEW.registry_revision::text)
            OR NOT EXISTS (SELECT FROM platform_model_credentials.owner o
                JOIN platform_model_credentials.binding_revision b
                ON b.registry_id=o.registry_id AND b.registry_revision=o.current_revision
                JOIN platform_model_credentials.generation g ON g.generation=b.generation
                WHERE o.registry_id=NEW.registry_id AND o.owner_id=NEW.owner_id
                AND b.registry_revision=NEW.registry_revision AND b.generation=NEW.generation
                AND NOT b.revoked AND (g.expires_at>clock_timestamp() OR (g.storage='encrypted_postgres' AND g.expires_at IS NULL))) THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF TG_TABLE_NAME='completion' THEN
        SELECT * INTO c FROM platform_provider_execution.claim WHERE id=NEW.claim_id;
        SELECT * INTO a FROM platform_provider_execution.admission WHERE id=c.admission_id FOR UPDATE;
        IF a.id IS NULL OR NEW.completed_at<c.created_at
            OR NEW.cost_minor_units<0 THEN
            RAISE EXCEPTION 'provider receipt source mismatch' USING ERRCODE='23514';
        END IF;
        IF NEW.status='passed' THEN
            configuration:=a.payload->'configuration';
            price:=configuration->'deepseek';
            IF configuration->>'protocol'='deepseek-chat/1' THEN
                computed:=(NEW.input_tokens*(price->>'input_minor_units_per_million')::bigint
                    +NEW.output_tokens*(price->>'output_minor_units_per_million')::bigint
                    +999999)/1000000;
                IF (NEW.cost_minor_units=computed
                    AND NEW.input_tokens>=0
                    AND NEW.output_tokens>=0) IS NOT TRUE THEN
                    RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                END IF;
            ELSIF configuration->>'protocol'='dashscope-compatible/1' THEN
                IF (NEW.evidence_kind='real_provider'
                    AND NEW.cost_minor_units IS NOT DISTINCT FROM c.reserved_minor_units
                    AND NEW.input_tokens BETWEEN 1 AND 1048576
                    AND NEW.output_tokens BETWEEN 0 AND 1048576) IS NOT TRUE THEN
                    RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                END IF;
            ELSIF configuration->>'protocol'='openai-compatible/1' THEN
                price:=configuration->'openai_compatible';
                IF price->>'model_type'='Chat' THEN
                    computed:=(NEW.input_tokens*(price->>'input_minor_units_per_million')::bigint
                        +NEW.output_tokens*(price->>'output_minor_units_per_million')::bigint
                        +999999)/1000000;
                    IF (NEW.cost_minor_units=computed
                        AND NEW.input_tokens>=0
                        AND NEW.output_tokens>=0) IS NOT TRUE THEN
                        RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                    END IF;
                ELSIF (NEW.evidence_kind='real_provider'
                    AND NEW.cost_minor_units IS NOT DISTINCT FROM c.reserved_minor_units
                    AND NEW.input_tokens BETWEEN 1 AND 1048576
                    AND NEW.output_tokens BETWEEN 0 AND 1048576) IS NOT TRUE THEN
                    RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
                END IF;
            ELSIF NEW.evidence_kind IS DISTINCT FROM 'synthetic_transport'
                OR NEW.cost_minor_units IS DISTINCT FROM c.reserved_minor_units THEN
                -- The generic wire seam has no independently established tariff.
                -- It cannot label a supplier call real or release unverified savings.
                RAISE EXCEPTION 'provider receipt tariff mismatch' USING ERRCODE='23514';
            END IF;
        END IF;
        RETURN NEW; -- Historical accounting is retained after expiry/revocation.
    END IF;
    SELECT * INTO a FROM platform_provider_execution.admission WHERE id=NEW.admission_id FOR UPDATE;
    IF a.id IS NULL OR NEW.owner_id IS DISTINCT FROM a.owner_id THEN
        RAISE EXCEPTION 'provider source mismatch' USING ERRCODE='23514';
    END IF;
    IF TG_TABLE_NAME='revocation' THEN RETURN NEW; END IF;
    IF (NEW.source='agent_intent') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'agent-intent-classification/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='routing_case_generation') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'routing-case-generation/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='agent_instruction_repair') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'agent-instruction-repair/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='dataset_analysis') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'dataset-analysis/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='dataqa_model') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'dataqa-model/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='process_analytics_model') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='routing_failure_diagnosis') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'routing-failure-diagnosis/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='agent_session_step') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'agent-session/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)
        OR a.expires_at<=clock_timestamp()
        OR NEW.created_at<a.created_at
        OR NEW.reserved_minor_units IS DISTINCT FROM
            (a.payload->'configuration'->>'max_cost_minor_units')::bigint THEN
        RAISE EXCEPTION 'provider admission unavailable' USING ERRCODE='23514';
    END IF;
    IF NEW.evidence_hash IS DISTINCT FROM a.evidence_digest
        OR NOT EXISTS (SELECT FROM platform_model_governance.registry r
            JOIN platform_model_credentials.owner o ON o.registry_id=r.id
            JOIN platform_model_credentials.binding_revision b ON b.registry_id=o.registry_id
                AND b.registry_revision=o.current_revision
            JOIN platform_model_credentials.generation g ON g.generation=b.generation
            JOIN platform_provider_execution.current_policy p ON p.id=a.policy_id
            WHERE r.id=a.registry_id AND r.revision=a.registry_revision AND NOT r.disabled
            AND b.registry_revision=a.registry_revision AND b.generation=a.generation
            AND NOT b.revoked AND (g.expires_at>clock_timestamp() OR (g.storage='encrypted_postgres' AND g.expires_at IS NULL))
            AND NOT p.disabled AND (p.revision=a.policy_revision OR
                (NEW.source IN ('agent_intent','agent_session_step') AND EXISTS (
                    SELECT FROM platform_provider_execution.policy_revision retained
                    WHERE retained.aggregate_id=p.id AND retained.revision=a.policy_revision)))) THEN
        RAISE EXCEPTION 'provider current source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT count(*),coalesce(sum(CASE WHEN f.status='passed'  THEN f.cost_minor_units
        ELSE q.reserved_minor_units END),0) INTO attempts,spent
        FROM platform_provider_execution.claim q
        LEFT JOIN platform_provider_execution.completion f ON f.claim_id=q.id
        WHERE q.admission_id=a.id;
    IF attempts>=a.attempt_limit THEN
        RAISE EXCEPTION 'provider budget exhausted' USING ERRCODE='23514';
    END IF;
    IF NEW.source='connection_test' THEN
        IF NEW.context_hash IS DISTINCT FROM encode(sha256(convert_to(
            '{"probe":"model-connection/1","question":"Synthetic connection check"}','UTF8')),'hex')
            OR NOT EXISTS (SELECT FROM platform_model_credentials.connection_test t
            WHERE t.id=NEW.source_id AND t.owner_id=NEW.owner_id
            AND t.registry_id=a.registry_id AND t.registry_revision=a.registry_revision
            AND t.generation=a.generation AND t.status='unknown' AND t.attempt_count=1
            AND t.completed_at IS NULL) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='routing_case_generation' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_agent.routing_case_generations g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_agent.routing_case_results x WHERE x.generation_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='agent_instruction_repair' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_agent.instruction_repairs g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_agent.instruction_repair_results x WHERE x.repair_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='dataset_analysis' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_dataset.analysis_call g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_dataset.analysis_call_result x WHERE x.call_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='dataqa_model' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_dataqa.model_call g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_dataqa.model_call_result x WHERE x.call_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='process_analytics_model' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_process_analytics.model_call g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_process_analytics.model_call_result x WHERE x.call_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='routing_failure_diagnosis' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_agent.failure_diagnoses g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_agent.failure_diagnosis_results x WHERE x.diagnosis_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='agent_session_step' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_conversation.session_steps s
            JOIN platform_conversation.session_runs r ON r.id=s.run_id
            JOIN platform_conversation.turns t ON t.id=r.turn_id AND t.revision=r.turn_revision
            JOIN platform_agent.versions v ON v.id=r.agent_version_id
            WHERE s.id=NEW.source_id AND t.status='routing' AND r.owner_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_conversation.session_run_endings x WHERE x.run_id=r.id)
            AND v.payload->'configuration'->'model_policy'=jsonb_build_object(
                'resource_id',a.policy_id::text,'version',a.policy_revision::text)) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='agent_intent' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_conversation.routing_claims r
            JOIN platform_conversation.turns t ON t.id=r.turn_id AND t.revision=r.turn_revision
            JOIN platform_agent.versions v ON v.id=r.agent_version_id
            WHERE r.id=NEW.source_id AND t.status='routing'
            AND r.payload->>'evidence_kind'='real_provider'
            AND v.payload->'configuration'->'model_policy'=jsonb_build_object(
                'resource_id',a.policy_id::text,'version',a.policy_revision::text)) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSE
        IF NEW.business_id IS DISTINCT FROM (a.payload->>'business_id')::uuid
            OR NEW.context_hash IS DISTINCT FROM a.payload->>'approved_context_hash'
            OR NOT EXISTS (SELECT FROM platform_business.analyst_turns t
            JOIN platform_business.analyst_conversations conversation_source ON conversation_source.id=t.conversation_id
            JOIN platform_business.drafts d ON d.business_id=t.business_id
            WHERE t.payload->'job'->>'id'=NEW.source_id::text
            AND t.owner_id=COALESCE(NEW.requested_by,NEW.owner_id)
            AND t.business_id=NEW.business_id AND t.status='generating'
            AND t.business_revision=(a.payload->>'business_revision')::bigint
            AND d.revision=t.business_revision AND conversation_source.status='active'
            AND conversation_source.revision=(t.payload->'request'->>'expected_conversation_revision')::bigint
            AND t.payload->'job'->>'context_hash'=NEW.context_hash) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    END IF;
    destination:=a.payload->'configuration'->'evidence'->'destination'->>'resource_id';
    FOR source IN SELECT * FROM platform_egress.policies p
        WHERE p.payload->>'environment'='TEST' AND (p.payload->>'scope'='platform'
            OR (NEW.source='analyst_job' AND p.payload->>'scope'='business'
                AND p.payload->>'business_id'=NEW.business_id::text)) LOOP
        egress_count:=egress_count+1;
        matched:=(source.payload->'destinations' ? destination)
            AND (source.payload->'classifications' ? 'Public');
        IF ((NEW.payload->'egress_revisions' @> jsonb_build_array(jsonb_build_array(source.id,source.revision)))
            AND source.payload->'enabled'='true'::jsonb
            AND ((source.payload->>'effect'='allow' AND matched)
                OR (source.payload->>'effect'='deny' AND NOT matched))) IS NOT TRUE THEN
            RAISE EXCEPTION 'provider egress denied' USING ERRCODE='23514';
        END IF;
        IF source.payload->>'effect'='allow' THEN
            IF source.payload->>'scope'='platform' THEN platform_allow:=true;
            ELSE business_allow:=true; END IF;
        END IF;
    END LOOP;
    IF NOT platform_allow OR (NEW.source='analyst_job' AND NOT business_allow)
        OR egress_count<>jsonb_array_length(NEW.payload->'egress_revisions') THEN
        RAISE EXCEPTION 'provider egress incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $function$;
