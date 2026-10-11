-- Unified configuration binding; explicit isolated validation/rollout only.
-- No secret, account grant, egress permission, price or dispatch is created here.
CREATE TABLE platform_provider_execution.configuration_command (
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    idempotency_key uuid NOT NULL,
    registry_id uuid NOT NULL,
    registry_revision bigint NOT NULL,
    expected_revision bigint,
    request_digest text NOT NULL CHECK(request_digest ~ '^[a-f0-9]{64}$'),
    secret_supplied boolean NOT NULL,
    trace_id uuid NOT NULL,
    PRIMARY KEY(actor_id,idempotency_key),
    FOREIGN KEY(registry_id,registry_revision)
      REFERENCES platform_model_governance.registry_revision(aggregate_id,revision) ON DELETE RESTRICT
);
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_provider_execution.configuration_command
 FOR EACH ROW EXECUTE FUNCTION platform_provider_execution.immutable();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_provider_execution.configuration_command
 FOR EACH STATEMENT EXECUTE FUNCTION platform_provider_execution.immutable();
CREATE TABLE platform_provider_execution.configuration_binding (
    id uuid PRIMARY KEY,
    registry_id uuid NOT NULL,
    registry_revision bigint NOT NULL,
    generation uuid NOT NULL,
    owner_id uuid NOT NULL,
    configuration jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    trace_id uuid NOT NULL,
    UNIQUE(registry_id,registry_revision,generation),
    FOREIGN KEY(registry_id,registry_revision,generation)
      REFERENCES platform_model_credentials.binding_revision(registry_id,registry_revision,generation) ON DELETE RESTRICT,
    FOREIGN KEY(registry_id,generation,owner_id)
      REFERENCES platform_model_credentials.generation(registry_id,generation,owner_id) ON DELETE RESTRICT,
    CHECK ((configuration->>'scope'='platform' AND configuration->>'pool'='platform_ai'
      AND configuration->>'environment'='TEST' AND configuration->>'data_location'='cloud'
      AND configuration->'bindings'=jsonb_build_object('business_modeling',
        jsonb_build_object('resource_id',registry_id,'version',registry_revision::text))) IS TRUE)
);
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_provider_execution.configuration_binding
 FOR EACH ROW EXECUTE FUNCTION platform_provider_execution.immutable();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_provider_execution.configuration_binding
 FOR EACH STATEMENT EXECUTE FUNCTION platform_provider_execution.immutable();
CREATE VIEW platform_provider_execution.current_policy AS
 SELECT id,revision,disabled,environment FROM platform_model_governance.policy
 UNION ALL
 SELECT b.id,1::bigint,(r.disabled OR r.revision<>b.registry_revision),'TEST'::text
 FROM platform_provider_execution.configuration_binding b
 JOIN platform_model_governance.registry r ON r.id=b.registry_id;
CREATE VIEW platform_provider_execution.policy_revision AS
 SELECT aggregate_id,revision,configuration FROM platform_model_governance.policy_revision
 UNION ALL
 SELECT id,1::bigint,configuration FROM platform_provider_execution.configuration_binding;
-- Both source kinds are immutable. The existing source guard validates the exact current
-- policy/configuration before admission and claim; it also preserves every original gate.
ALTER TABLE platform_provider_execution.admission DROP CONSTRAINT admission_policy_id_policy_revision_fkey;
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
                AND price->>'model'=NEW.payload->>'model_name' AND length(price->>'model') BETWEEN 1 AND 200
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
            FROM platform_provider_execution.current_policy p
            JOIN platform_provider_execution.policy_revision v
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
            JOIN platform_provider_execution.current_policy p ON p.id=a.policy_id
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
