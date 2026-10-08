-- CR-S6-LOCAL-MODEL-001 / CR-S5-RMD-001 A3. No secrets, grants or automatic admission.
CREATE SCHEMA platform_provider_execution;
CREATE TABLE platform_provider_execution.admission (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    registry_id uuid NOT NULL,
    registry_revision bigint NOT NULL,
    generation uuid NOT NULL,
    policy_id uuid NOT NULL,
    policy_revision bigint NOT NULL,
    budget_id uuid NOT NULL,
    budget_version text NOT NULL CHECK (length(budget_version) BETWEEN 1 AND 200),
    total_minor_units bigint NOT NULL CHECK (total_minor_units BETWEEN 1 AND 1000000000),
    attempt_limit integer NOT NULL CHECK (attempt_limit BETWEEN 1 AND 100),
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL CHECK (expires_at>created_at),
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    canonical text NOT NULL,
    digest text NOT NULL,
    evidence_canonical text NOT NULL,
    evidence_digest text NOT NULL,
    CHECK ((evidence_canonical::jsonb=payload->'configuration'->'evidence'
        AND evidence_digest=encode(sha256(convert_to(evidence_canonical,'UTF8')),'hex')) IS TRUE),
    UNIQUE (budget_id,budget_version),
    FOREIGN KEY (registry_id,registry_revision,generation)
        REFERENCES platform_model_credentials.binding_revision(registry_id,registry_revision,generation)
        ON DELETE RESTRICT,
    FOREIGN KEY (registry_id,generation,owner_id)
        REFERENCES platform_model_credentials.generation(registry_id,generation,owner_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (policy_id,policy_revision)
        REFERENCES platform_model_governance.policy_revision(aggregate_id,revision) ON DELETE RESTRICT,
    CHECK ((canonical::jsonb=payload AND digest=encode(sha256(convert_to(canonical,'UTF8')),'hex')) IS TRUE),
    CHECK ((payload->>'id'=id::text AND payload->>'owner_id'=owner_id::text
        AND payload->>'registry_id'=registry_id::text
        AND (payload->>'registry_revision')::bigint=registry_revision
        AND payload->>'credential_generation'=generation::text
        AND payload->>'policy_id'=policy_id::text AND (payload->>'policy_revision')::bigint=policy_revision
        AND payload->'configuration'->'budget_reference'->>'resource_id'=budget_id::text
        AND payload->'configuration'->'budget_reference'->>'version'=budget_version
        AND (payload->>'total_minor_units')::bigint=total_minor_units
        AND (payload->>'attempt_limit')::integer=attempt_limit
        AND (payload->>'created_at')::timestamptz=created_at
        AND (payload->>'expires_at')::timestamptz=expires_at AND payload->>'trace_id'=trace_id::text) IS TRUE)
);
CREATE TABLE platform_provider_execution.revocation (
    admission_id uuid PRIMARY KEY REFERENCES platform_provider_execution.admission(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    revoked_at timestamptz NOT NULL
);
CREATE TABLE platform_provider_execution.claim (
    id uuid PRIMARY KEY,
    admission_id uuid NOT NULL REFERENCES platform_provider_execution.admission(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    source text NOT NULL CHECK (source IN ('connection_test','analyst_job')),
    source_id uuid NOT NULL UNIQUE CHECK (source_id=id),
    business_id uuid REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    context_hash text NOT NULL CHECK (context_hash ~ '^[a-f0-9]{64}$'),
    evidence_hash text NOT NULL CHECK (evidence_hash ~ '^[a-f0-9]{64}$'),
    reserved_minor_units bigint NOT NULL CHECK (reserved_minor_units BETWEEN 1 AND 1000000),
    created_at timestamptz NOT NULL,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    canonical text NOT NULL,
    digest text NOT NULL,
    CHECK ((source='analyst_job')=(business_id IS NOT NULL)),
    CHECK ((canonical::jsonb=payload AND digest=encode(sha256(convert_to(canonical,'UTF8')),'hex')) IS TRUE),
    CHECK ((payload->>'id'=id::text AND payload->>'admission_id'=admission_id::text
        AND payload->>'owner_id'=owner_id::text AND payload->>'source'=source
        AND payload->>'source_id'=source_id::text
        AND (payload->>'business_id')::uuid IS NOT DISTINCT FROM business_id
        AND payload->>'context_hash'=context_hash AND payload->>'evidence_hash'=evidence_hash
        AND (payload->>'reserved_minor_units')::bigint=reserved_minor_units
        AND (payload->>'created_at')::timestamptz=created_at AND payload->>'trace_id'=trace_id::text
        AND jsonb_array_length(payload->'egress_revisions') BETWEEN 1 AND 1000) IS TRUE)
);
CREATE INDEX provider_admission_claims ON platform_provider_execution.claim(admission_id);
CREATE TABLE platform_provider_execution.completion (
    claim_id uuid PRIMARY KEY REFERENCES platform_provider_execution.claim(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('passed','unknown','blocked')),
    evidence_kind text CHECK (evidence_kind IN ('real_provider','synthetic_transport')),
    cost_minor_units bigint CHECK (cost_minor_units BETWEEN 0 AND 1000000000),
    input_tokens bigint CHECK (input_tokens BETWEEN 0 AND 1000000000),
    output_tokens bigint CHECK (output_tokens BETWEEN 0 AND 1000000000),
    output_hash text CHECK (output_hash ~ '^[a-f0-9]{64}$'),
    completed_at timestamptz NOT NULL,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    canonical text NOT NULL,
    digest text NOT NULL,
    CHECK ((canonical::jsonb=payload AND digest=encode(sha256(convert_to(canonical,'UTF8')),'hex')) IS TRUE),
    CHECK ((payload->>'claim_id'=claim_id::text AND payload->>'status'=status
        AND payload->>'evidence_kind' IS NOT DISTINCT FROM evidence_kind
        AND (payload->>'cost_minor_units')::bigint IS NOT DISTINCT FROM cost_minor_units
        AND (payload->>'input_tokens')::bigint IS NOT DISTINCT FROM input_tokens
        AND (payload->>'output_tokens')::bigint IS NOT DISTINCT FROM output_tokens
        AND payload->>'output_hash' IS NOT DISTINCT FROM output_hash
        AND (payload->>'completed_at')::timestamptz=completed_at
        AND payload->>'trace_id'=trace_id::text) IS TRUE),
    CHECK ((
        (status='passed' AND evidence_kind IS NOT NULL AND cost_minor_units IS NOT NULL
            AND input_tokens IS NOT NULL AND output_tokens IS NOT NULL AND output_hash IS NOT NULL)
        OR (status IN ('unknown','blocked') AND evidence_kind IS NULL AND cost_minor_units IS NULL
            AND input_tokens IS NULL AND output_tokens IS NULL AND output_hash IS NULL)
    ) IS TRUE)
);
CREATE TABLE platform_provider_execution.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    admission_id uuid NOT NULL REFERENCES platform_provider_execution.admission(id) ON DELETE RESTRICT,
    claim_id uuid REFERENCES platform_provider_execution.claim(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN ('admitted','revoked','reserved','completed')),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL,
    CHECK ((operation IN ('reserved','completed'))=(claim_id IS NOT NULL))
);
CREATE UNIQUE INDEX provider_one_admission_event ON platform_provider_execution.outbox(admission_id,operation)
    WHERE claim_id IS NULL;
CREATE UNIQUE INDEX provider_one_call_event ON platform_provider_execution.outbox(claim_id,operation)
    WHERE claim_id IS NOT NULL;
CREATE FUNCTION platform_provider_execution.immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'provider accounting immutable' USING ERRCODE='23514'; END; $$;
CREATE FUNCTION platform_provider_execution.source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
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
            JOIN platform_business.analyst_conversations c ON c.id=t.conversation_id
            JOIN platform_business.drafts d ON d.business_id=t.business_id
            WHERE t.payload->'job'->>'id'=NEW.source_id::text AND t.owner_id=NEW.owner_id
            AND t.business_id=NEW.business_id AND t.status='generating'
            AND t.business_revision=(a.payload->>'business_revision')::bigint
            AND d.revision=t.business_revision AND c.status='active'
            AND c.revision=(t.payload->'request'->>'expected_conversation_revision')::bigint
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
CREATE FUNCTION platform_provider_execution.event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a record; c record; source_trace uuid; source_time timestamptz;
BEGIN
    SELECT * INTO a FROM platform_provider_execution.admission WHERE id=NEW.admission_id;
    IF NEW.operation='admitted' THEN source_trace:=a.trace_id; source_time:=a.created_at;
    ELSIF NEW.operation='revoked' THEN
        SELECT trace_id,revoked_at INTO source_trace,source_time
            FROM platform_provider_execution.revocation WHERE admission_id=a.id;
    ELSE
        SELECT * INTO c FROM platform_provider_execution.claim WHERE id=NEW.claim_id;
        IF c.admission_id IS DISTINCT FROM a.id THEN
            RAISE EXCEPTION 'provider event source mismatch' USING ERRCODE='23514';
        END IF;
        IF NEW.operation='reserved' THEN source_trace:=c.trace_id; source_time:=c.created_at;
        ELSE SELECT trace_id,completed_at INTO source_trace,source_time
            FROM platform_provider_execution.completion WHERE claim_id=c.id; END IF;
    END IF;
    IF NEW.owner_id IS DISTINCT FROM a.owner_id OR NEW.trace_id IS DISTINCT FROM source_trace
        OR NEW.occurred_at IS DISTINCT FROM source_time OR source_trace IS NULL THEN
        RAISE EXCEPTION 'provider event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE FUNCTION platform_provider_execution.atomic_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE present boolean;
BEGIN
    IF TG_TABLE_NAME='admission' THEN SELECT EXISTS (SELECT FROM platform_provider_execution.outbox
        WHERE admission_id=NEW.id AND operation='admitted') INTO present;
    ELSIF TG_TABLE_NAME='revocation' THEN SELECT EXISTS (SELECT FROM platform_provider_execution.outbox
        WHERE admission_id=NEW.admission_id AND operation='revoked') INTO present;
    ELSIF TG_TABLE_NAME='claim' THEN SELECT EXISTS (SELECT FROM platform_provider_execution.outbox
        WHERE claim_id=NEW.id AND operation='reserved') INTO present;
    ELSE SELECT EXISTS (SELECT FROM platform_provider_execution.outbox
        WHERE claim_id=NEW.claim_id AND operation='completed') INTO present; END IF;
    IF present IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'provider atomic journal incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END; $$;
DO $$ DECLARE item text; BEGIN
    FOREACH item IN ARRAY ARRAY['admission','revocation','claim','completion','outbox'] LOOP
        EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_provider_execution.%I '
            'FOR EACH ROW EXECUTE FUNCTION platform_provider_execution.immutable()',item);
        EXECUTE format('CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_provider_execution.%I '
            'FOR EACH STATEMENT EXECUTE FUNCTION platform_provider_execution.immutable()',item);
        IF item<>'outbox' THEN
            EXECUTE format('CREATE TRIGGER source BEFORE INSERT ON platform_provider_execution.%I '
                'FOR EACH ROW EXECUTE FUNCTION platform_provider_execution.source_guard()',item);
            EXECUTE format('CREATE CONSTRAINT TRIGGER atomic AFTER INSERT ON platform_provider_execution.%I '
                'DEFERRABLE INITIALLY DEFERRED FOR EACH ROW '
                'EXECUTE FUNCTION platform_provider_execution.atomic_guard()',item);
        END IF;
    END LOOP;
END; $$;
CREATE TRIGGER source BEFORE INSERT ON platform_provider_execution.outbox
    FOR EACH ROW EXECUTE FUNCTION platform_provider_execution.event_guard();
