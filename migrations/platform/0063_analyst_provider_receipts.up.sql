-- Additive Provider evidence only. Legacy 0035/0041 payloads and hashes are not rewritten.
ALTER TABLE platform_business.analyst_turns DROP CONSTRAINT analyst_turns_check;
ALTER TABLE platform_business.analyst_turns ADD CONSTRAINT analyst_turns_check CHECK ((
    (payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
    AND (payload->>'owner_id')::uuid=owner_id AND (payload->>'business_id')::uuid=business_id
    AND (payload->'request'->>'expected_business_revision')::integer=business_revision
    AND payload->'request'->>'idempotency_key'=key AND (payload->>'revision')::integer=revision
    AND payload->>'status'=status AND payload->>'input_hash' ~ '^[a-f0-9]{64}$'
    AND ((NOT payload ? 'execution_kind' AND payload->>'evidence_kind'='test_adapter')
        OR (payload->>'execution_kind'='provider_execution' AND status<>'accepted'
            AND jsonb_typeof(payload->'job')='object'
            AND ((status IN ('generating','cancelled','failed')
                AND payload->'evidence_kind'='null'::jsonb
                AND payload->'provider_result'='null'::jsonb
                AND payload->'provider_result_canonical'='null'::jsonb
                AND payload->'result_hash'='null'::jsonb
                AND payload->'questions'='[]'::jsonb AND payload->'proposal_id'='null'::jsonb)
            OR (status IN ('questions','proposal')
                AND payload->>'evidence_kind' IN ('real_provider','synthetic_transport')
                AND jsonb_typeof(payload->'provider_result')='object'
                AND payload->>'result_hash' ~ '^[a-f0-9]{64}$'))))) IS TRUE);
ALTER TABLE platform_business.analyst_turns
    ADD COLUMN provider_admission_id uuid GENERATED ALWAYS AS
        (CASE WHEN payload->>'execution_kind'='provider_execution'
         THEN (payload->'job'->>'provider_admission_id')::uuid END) STORED
        REFERENCES platform_provider_execution.admission(id) ON DELETE RESTRICT,
    ADD COLUMN provider_receipt_claim_id uuid GENERATED ALWAYS AS
        (CASE WHEN payload->>'execution_kind'='provider_execution'
         THEN (payload->'provider_result'->'receipt'->>'claim_id')::uuid END) STORED
        REFERENCES platform_provider_execution.completion(claim_id) ON DELETE RESTRICT;
CREATE UNIQUE INDEX analyst_provider_job_unique ON platform_business.analyst_turns
    (((payload->'job'->>'id')::uuid)) WHERE payload->>'execution_kind'='provider_execution';

CREATE FUNCTION platform_business.analyst_provider_turn_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE j jsonb; r jsonb; a record; receipt record; history jsonb;
BEGIN
    IF TG_OP='INSERT' THEN
        RAISE EXCEPTION 'initial legacy accepted turn required' USING ERRCODE='23514';
    END IF;
    IF NEW.revision<>OLD.revision+1 OR (NEW.payload-ARRAY[
        'status','revision','trace_id','updated_at','job','questions','proposal_id','result_hash',
        'execution_kind','provider_result','provider_result_canonical','evidence_kind']) IS DISTINCT FROM
        (OLD.payload-ARRAY['status','revision','trace_id','updated_at','job','questions','proposal_id',
        'result_hash','execution_kind','provider_result','provider_result_canonical','evidence_kind']) THEN
        RAISE EXCEPTION 'immutable provider Analyst source' USING ERRCODE='23514';
    END IF;
    j:=NEW.payload->'job'; r:=NEW.payload->'provider_result';
    IF ((j->>'id')::uuid IS NOT NULL AND (j->>'turn_id')::uuid=NEW.id AND j->>'context_hash' ~ '^[a-f0-9]{64}$'
        AND (j->>'context_canonical')::jsonb=j->'context'
        AND encode(sha256(convert_to(j->>'context_canonical','UTF8')),'hex')=j->>'context_hash'
        AND j->'context'->>'schema_version'='provider-analyst-context/1'
        AND j->'context'->>'pool_kind'='platform_ai'
        AND j->'context'->>'task'='business_modeling'
        AND (j->'context'->>'business_id')::uuid=NEW.business_id
        AND (j->'context'->>'business_revision')::integer=NEW.business_revision) IS NOT TRUE THEN
        RAISE EXCEPTION 'provider Analyst context mismatch' USING ERRCODE='23514';
    END IF;
    SELECT * INTO a FROM platform_provider_execution.admission WHERE id=(j->>'provider_admission_id')::uuid;
    IF (a.owner_id=NEW.owner_id AND (a.payload->>'business_id')::uuid=NEW.business_id
        AND (a.payload->>'business_revision')::integer=NEW.business_revision
        AND a.payload->>'approved_context_hash'=j->>'context_hash') IS NOT TRUE THEN
        RAISE EXCEPTION 'provider Analyst admission mismatch' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT FROM platform_business.analyst_conversations c
        JOIN platform_business.drafts d ON d.business_id=c.business_id
        WHERE c.id=NEW.conversation_id AND c.owner_id=NEW.owner_id AND c.business_id=NEW.business_id
        AND c.status='active' AND c.revision=(NEW.payload->'request'->>'expected_conversation_revision')::integer
        AND d.revision=NEW.business_revision AND d.blueprint=j->'context'->'authoritative_draft') THEN
        RAISE EXCEPTION 'current provider Analyst source required' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT FROM platform_business.analyst_messages m WHERE m.id=(NEW.payload->>'message_id')::uuid
        AND m.turn_id=NEW.id AND m.role='user' AND m.payload=j->'context'->'message') THEN
        RAISE EXCEPTION 'provider Analyst message mismatch' USING ERRCODE='23514';
    END IF;
    SELECT jsonb_agg(h.payload ORDER BY h.sequence) INTO history FROM (
        SELECT m.payload,m.sequence FROM platform_business.analyst_messages m
        WHERE m.conversation_id=NEW.conversation_id AND m.sequence<=(
            SELECT sequence FROM platform_business.analyst_messages WHERE id=(NEW.payload->>'message_id')::uuid)
        ORDER BY m.sequence DESC LIMIT 100) h;
    IF history IS DISTINCT FROM j->'context'->'conversation_history' THEN
        RAISE EXCEPTION 'provider Analyst history mismatch' USING ERRCODE='23514';
    END IF;
    IF OLD.status='accepted' AND NOT OLD.payload ? 'execution_kind' AND NEW.status='generating' THEN
        IF a.expires_at<=clock_timestamp() OR EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id) THEN
            RAISE EXCEPTION 'provider Analyst admission unavailable' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF (OLD.status='generating' AND OLD.payload->>'execution_kind'='provider_execution'
        AND NEW.status IN ('questions','proposal') AND j=OLD.payload->'job') IS NOT TRUE THEN
        RAISE EXCEPTION 'invalid provider Analyst transition' USING ERRCODE='23514';
    END IF;
    SELECT f.* INTO receipt FROM platform_provider_execution.completion f
        JOIN platform_provider_execution.claim q ON q.id=f.claim_id
        WHERE q.id=(j->>'id')::uuid AND q.source_id=q.id AND q.source='analyst_job'
        AND q.admission_id=a.id AND q.owner_id=NEW.owner_id AND q.business_id=NEW.business_id
        AND q.context_hash=j->>'context_hash' AND q.evidence_hash=a.evidence_digest;
    IF (receipt.status='passed' AND receipt.evidence_kind=NEW.payload->>'evidence_kind'
        AND r->'receipt'->>'evidence_kind'=receipt.evidence_kind
        AND (r->'receipt'->>'claim_id')::uuid=receipt.claim_id
        AND (r->>'job_id')::uuid=receipt.claim_id AND (r->>'turn_id')::uuid=NEW.id
        AND r->>'context_hash'=j->>'context_hash'
        AND (r->>'output_canonical')::jsonb=jsonb_build_object('output',r->'response')
        AND encode(sha256(convert_to(r->>'output_canonical','UTF8')),'hex')=receipt.output_hash
        AND (NEW.payload->>'provider_result_canonical')::jsonb=r
        AND encode(sha256(convert_to(NEW.payload->>'provider_result_canonical','UTF8')),'hex')=NEW.payload->>'result_hash') IS NOT TRUE THEN
        RAISE EXCEPTION 'provider Analyst receipt mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.status='questions' THEN
        IF (r->'response'->>'kind'='questions' AND r->'response'->'questions'=NEW.payload->'questions'
            AND jsonb_array_length(NEW.payload->'questions') BETWEEN 1 AND 12
            AND NEW.payload->'proposal_id'='null'::jsonb) IS NOT TRUE THEN
            RAISE EXCEPTION 'provider Analyst questions mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.payload->'questions' IS DISTINCT FROM '[]'::jsonb OR NOT EXISTS (
        SELECT FROM platform_business.proposals p WHERE p.id=(NEW.payload->>'proposal_id')::uuid
        AND p.business_id=NEW.business_id AND p.base_revision=NEW.business_revision AND p.status='pending'
        AND r->'response'->>'kind'='interview' AND p.payload->'interview'=r->'response'->'interview') THEN
        RAISE EXCEPTION 'provider Analyst proposal mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER analyst_turn_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW WHEN (NEW.status NOT IN ('cancelled','failed') AND NOT (NEW.payload ? 'execution_kind'))
EXECUTE FUNCTION platform_business.analyst_turn_guard();
CREATE TRIGGER analyst_provider_turn_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW WHEN (NEW.status NOT IN ('cancelled','failed') AND NEW.payload ? 'execution_kind')
EXECUTE FUNCTION platform_business.analyst_provider_turn_guard();

CREATE FUNCTION platform_provider_execution.analyst_binding_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM platform_business.analyst_turns t
        JOIN platform_provider_execution.admission a ON a.id=NEW.admission_id
        WHERE t.payload->>'execution_kind'='provider_execution'
        AND (t.payload->'job'->>'id')::uuid=NEW.id AND NEW.source_id=NEW.id
        AND (t.payload->'job'->>'provider_admission_id')::uuid=a.id
        AND t.owner_id=NEW.owner_id AND t.business_id=NEW.business_id
        AND t.payload->'job'->>'context_hash'=NEW.context_hash
        AND a.payload->>'approved_context_hash'=NEW.context_hash
        AND a.evidence_digest=NEW.evidence_hash
        AND (a.payload->>'business_id')::uuid=t.business_id
        AND (a.payload->>'business_revision')::integer=t.business_revision) THEN
        RAISE EXCEPTION 'provider Analyst claim binding mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER analyst_binding_source BEFORE INSERT ON platform_provider_execution.claim
FOR EACH ROW WHEN (NEW.source='analyst_job') EXECUTE FUNCTION platform_provider_execution.analyst_binding_guard();

CREATE FUNCTION platform_business.analyst_provider_atomic_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE expected_text text;
BEGIN
    IF NOT EXISTS (SELECT FROM platform_business.analyst_turn_revisions r
        JOIN platform_business.analyst_outbox e ON e.turn_id=r.turn_id AND e.revision=r.revision
        WHERE r.turn_id=NEW.id AND r.revision=NEW.revision AND r.payload=NEW.payload
        AND e.conversation_id=NEW.conversation_id AND e.owner_id=NEW.owner_id
        AND e.trace_id=(NEW.payload->>'trace_id')::uuid AND e.operation='analyst.'||NEW.status) THEN
        RAISE EXCEPTION 'provider Analyst retained revision and Outbox required' USING ERRCODE='23514';
    END IF;
    IF NEW.status IN ('questions','proposal') THEN
        IF NEW.status='questions' THEN
            SELECT string_agg(value,E'\n' ORDER BY n) INTO expected_text
            FROM jsonb_array_elements_text(NEW.payload->'questions') WITH ORDINALITY q(value,n);
        ELSE expected_text:=NEW.payload->'provider_result'->'response'->'interview'->>'statement';
        END IF;
        IF NOT EXISTS (SELECT FROM platform_business.analyst_messages m WHERE m.turn_id=NEW.id
            AND m.conversation_id=NEW.conversation_id AND m.owner_id=NEW.owner_id
            AND m.role='assistant' AND m.payload->>'text'=expected_text) THEN
            RAISE EXCEPTION 'provider Analyst assistant source required' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE CONSTRAINT TRIGGER analyst_provider_complete AFTER INSERT OR UPDATE ON platform_business.analyst_turns
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.payload ? 'execution_kind')
EXECUTE FUNCTION platform_business.analyst_provider_atomic_guard();

-- Correct the 0062 record c / SQL alias c collision on its first Analyst path.
-- All original admission, budget, authority and egress assertions are retained.
CREATE OR REPLACE FUNCTION platform_provider_execution.source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a record; c record; source record; spent bigint; attempts bigint; configuration jsonb;
    price jsonb; computed bigint; destination text; matched boolean;
    egress_count integer:=0; platform_allow boolean:=false; business_allow boolean:=false;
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
        IF source.environment IS DISTINCT FROM 'TEST' OR source.disabled IS DISTINCT FROM false
            OR source.revision IS DISTINCT FROM NEW.registry_revision
            OR source.configuration->>'endpoint' IS DISTINCT FROM configuration->>'endpoint'
            OR source.configuration->>'provider' IS DISTINCT FROM NEW.payload->>'provider_name'
            OR source.configuration->>'model_id' IS DISTINCT FROM NEW.payload->>'model_name'
            OR NEW.expires_at<=clock_timestamp()
            OR configuration->'evidence'->>'pool' IS DISTINCT FROM 'platform_ai'
            OR configuration->'evidence'->>'task' IS DISTINCT FROM 'business_modeling'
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
                AND b.owner_id=NEW.owner_id AND d.revision=(NEW.payload->>'business_revision')::bigint
                AND NEW.payload->>'approved_context_hash' ~ '^[a-f0-9]{64}$')) THEN
            RAISE EXCEPTION 'provider business admission mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'protocol'='deepseek-chat/1' THEN
            price:=configuration->'deepseek';
            IF (jsonb_typeof(price)='object'
                AND price ?& ARRAY['model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']
                AND price-ARRAY['model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']='{}'::jsonb
                AND price->>'model'=NEW.payload->>'model_name' AND price->>'model'='deepseek-flash'
                AND configuration->>'endpoint'='https://api.deepseek.com/chat/completions'
                AND jsonb_typeof(price->'max_tokens')='number' AND price->>'max_tokens' ~ '^[0-9]+$'
                AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216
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
        ELSIF (configuration->>'protocol'='s5-structured-json/1'
            AND configuration->'deepseek'='null'::jsonb) IS NOT TRUE THEN
            RAISE EXCEPTION 'provider protocol unqualified' USING ERRCODE='23514';
        END IF;
        SELECT v.configuration,p.revision,p.disabled,p.environment INTO source
            FROM platform_model_governance.policy p
            JOIN platform_model_governance.policy_revision v
            ON v.aggregate_id=p.id AND v.revision=p.revision WHERE p.id=NEW.policy_id;
        IF source.revision IS DISTINCT FROM NEW.policy_revision OR source.disabled IS DISTINCT FROM false
            OR source.environment IS DISTINCT FROM 'TEST'
            OR source.configuration->>'pool' IS DISTINCT FROM 'platform_ai'
            OR source.configuration->>'scope' IS DISTINCT FROM 'platform'
            OR source.configuration->'bindings'->'business_modeling' IS DISTINCT FROM
                jsonb_build_object('resource_id',NEW.registry_id,'version',NEW.registry_revision::text)
            OR NOT EXISTS (SELECT FROM platform_model_credentials.owner o
                JOIN platform_model_credentials.binding_revision b
                ON b.registry_id=o.registry_id AND b.registry_revision=o.current_revision
                JOIN platform_model_credentials.generation g ON g.generation=b.generation
                WHERE o.registry_id=NEW.registry_id AND o.owner_id=NEW.owner_id
                AND b.registry_revision=NEW.registry_revision AND b.generation=NEW.generation
                AND NOT b.revoked AND g.expires_at>clock_timestamp()) THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF TG_TABLE_NAME='completion' THEN
        SELECT * INTO c FROM platform_provider_execution.claim WHERE id=NEW.claim_id;
        SELECT * INTO a FROM platform_provider_execution.admission WHERE id=c.admission_id FOR UPDATE;
        IF a.id IS NULL OR NEW.completed_at<c.created_at
            OR NEW.cost_minor_units>c.reserved_minor_units THEN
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
                    AND NEW.input_tokens<=1048576
                    AND NEW.output_tokens<=(price->>'max_tokens')::bigint) IS NOT TRUE THEN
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
            JOIN platform_model_governance.policy p ON p.id=a.policy_id
            WHERE r.id=a.registry_id AND r.revision=a.registry_revision AND NOT r.disabled
            AND b.registry_revision=a.registry_revision AND b.generation=a.generation
            AND NOT b.revoked AND g.expires_at>clock_timestamp()
            AND p.revision=a.policy_revision AND NOT p.disabled) THEN
        RAISE EXCEPTION 'provider current source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT count(*),coalesce(sum(CASE WHEN f.status='passed'  THEN f.cost_minor_units
        ELSE q.reserved_minor_units END),0) INTO attempts,spent
        FROM platform_provider_execution.claim q
        LEFT JOIN platform_provider_execution.completion f ON f.claim_id=q.id
        WHERE q.admission_id=a.id;
    IF attempts>=a.attempt_limit OR spent+NEW.reserved_minor_units>a.total_minor_units THEN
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
    ELSE
        IF NEW.business_id IS DISTINCT FROM (a.payload->>'business_id')::uuid
            OR NEW.context_hash IS DISTINCT FROM a.payload->>'approved_context_hash'
            OR NOT EXISTS (SELECT FROM platform_business.analyst_turns t
            JOIN platform_business.analyst_conversations conversation_source ON conversation_source.id=t.conversation_id
            JOIN platform_business.drafts d ON d.business_id=t.business_id
            WHERE t.payload->'job'->>'id'=NEW.source_id::text AND t.owner_id=NEW.owner_id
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
END; $$;
