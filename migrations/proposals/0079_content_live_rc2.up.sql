-- CR-RAGFLOW-RC2 A-E: additive receipt storage. No grants, startup DDL or admission switch.
-- Draft for independently owned disposable validation; not registered for retained TEST apply.
CREATE TABLE platform_content.live_qualification (
    id uuid PRIMARY KEY,
    generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    issued_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    CHECK (expires_at > issued_at AND expires_at <= issued_at + interval '24 hours'),
    CHECK (payload->>'provenance' IS NOT NULL AND payload->>'provenance'='trusted_live_rc2'),
    CHECK (payload->>'id' IS NOT NULL AND (payload->>'id')::uuid=id),
    CHECK (payload#>>'{material,generation_id}' IS NOT NULL
        AND (payload#>>'{material,generation_id}')::uuid=generation_id),
    CHECK (payload#>>'{material,profile,adapter_profile}' IS NOT NULL
        AND payload#>>'{material,profile,adapter_profile}'='ragflow100rc2.qualified.v1'),
    CHECK (payload#>>'{material,profile,source_commit}' IS NOT NULL
        AND payload#>>'{material,profile,source_commit}'='ac29b4b29928ca65d3efca19b6cfae3f86069b81'),
    CHECK (payload->>'actor_id' IS NOT NULL AND (payload->>'actor_id')::uuid=actor_id),
    CHECK ((payload#>>'{material,issued_at}')::timestamptz=issued_at),
    CHECK ((payload#>>'{material,expires_at}')::timestamptz=expires_at),
    UNIQUE (id,generation_id,actor_id)
);
CREATE TABLE platform_content.live_qualification_revocation (
    qualification_id uuid PRIMARY KEY REFERENCES platform_content.live_qualification(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    reason_code text NOT NULL CHECK (reason_code IN
      ('dependency_revoked','model_revoked','credential_revoked','budget_revoked','egress_revoked','issuer_revoked')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT
);
CREATE TABLE platform_content.live_processing_admission (
    target_id uuid NOT NULL,
    state_revision integer NOT NULL,
    qualification_id uuid NOT NULL REFERENCES platform_content.live_qualification(id) ON DELETE RESTRICT,
    PRIMARY KEY (target_id,state_revision),
    FOREIGN KEY (target_id,state_revision) REFERENCES platform_content.processing_journal(intent_id,state_revision)
      ON DELETE RESTRICT
);
CREATE TABLE platform_content.live_operation (
    id uuid PRIMARY KEY,
    target_id uuid NOT NULL,
    state_revision integer NOT NULL,
    generation_id uuid NOT NULL,
    attempt_id uuid NOT NULL,
    fence uuid NOT NULL,
    qualification_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('create_dataset','upload_source','parse_documents')),
    source_id uuid REFERENCES platform_content.source(id) ON DELETE RESTRICT,
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    CHECK ((kind='upload_source')=(source_id IS NOT NULL)),
    FOREIGN KEY (target_id,state_revision) REFERENCES platform_content.processing_journal(intent_id,state_revision)
      ON DELETE RESTRICT,
    FOREIGN KEY (qualification_id,generation_id,actor_id)
      REFERENCES platform_content.live_qualification(id,generation_id,actor_id) ON DELETE RESTRICT,
    UNIQUE NULLS NOT DISTINCT (target_id,attempt_id,kind,source_id),
    UNIQUE (id,generation_id)
);
CREATE TABLE platform_content.live_operation_result (
    operation_id uuid PRIMARY KEY REFERENCES platform_content.live_operation(id) ON DELETE RESTRICT,
    disposition text NOT NULL CHECK (disposition IN ('acknowledged','unknown')),
    response_digest text NOT NULL CHECK (response_digest ~ '^[0-9a-f]{64}$'),
    dataset_id text CHECK (dataset_id ~ '^[A-Za-z0-9_-]{1,128}$'),
    document_id text CHECK (document_id ~ '^[A-Za-z0-9_-]{1,128}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    CHECK (disposition<>'unknown' OR (dataset_id IS NULL AND document_id IS NULL)),
    CHECK (document_id IS NULL OR dataset_id IS NOT NULL)
);
CREATE TABLE platform_content.live_engine_mapping (
    generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
    source_id uuid NOT NULL REFERENCES platform_content.source(id) ON DELETE RESTRICT,
    file_id uuid NOT NULL,
    sha256 text NOT NULL,
    operation_id uuid NOT NULL UNIQUE REFERENCES platform_content.live_operation_result(operation_id) ON DELETE RESTRICT,
    dataset_id text NOT NULL CHECK (dataset_id ~ '^[A-Za-z0-9_-]{1,128}$'),
    document_id text NOT NULL CHECK (document_id ~ '^[A-Za-z0-9_-]{1,128}$'),
    PRIMARY KEY (generation_id,source_id),
    UNIQUE (generation_id,document_id),
    FOREIGN KEY (file_id,sha256) REFERENCES platform_content.file(id,sha256) ON DELETE RESTRICT
);
CREATE TABLE platform_content.live_completion (
    id uuid PRIMARY KEY,
    target_id uuid NOT NULL,
    state_revision integer NOT NULL,
    generation_id uuid NOT NULL UNIQUE REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    FOREIGN KEY (target_id,state_revision) REFERENCES platform_content.processing_journal(intent_id,state_revision)
      ON DELETE RESTRICT,
    UNIQUE (id,generation_id)
);
CREATE TABLE platform_content.live_publication (
    id uuid PRIMARY KEY,
    asset_id uuid NOT NULL,
    source_revision integer NOT NULL,
    generation_id uuid NOT NULL,
    completion_id uuid NOT NULL,
    qualification_id uuid NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    command_key uuid NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    FOREIGN KEY (qualification_id,generation_id,actor_id)
      REFERENCES platform_content.live_qualification(id,generation_id,actor_id) ON DELETE RESTRICT,
    UNIQUE (asset_id,source_revision),
    UNIQUE (asset_id,actor_id,command_key),
    FOREIGN KEY (asset_id,source_revision) REFERENCES platform_content.asset_revision(asset_id,revision) ON DELETE RESTRICT,
    FOREIGN KEY (completion_id,generation_id) REFERENCES platform_content.live_completion(id,generation_id) ON DELETE RESTRICT
);

ALTER TABLE platform_content.live_qualification ADD CONSTRAINT live_qualification_payload_columns CHECK (
    (payload->>'id')::uuid IS NOT DISTINCT FROM id
    AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
    AND (payload->>'trace_id')::uuid IS NOT DISTINCT FROM trace_id
    AND (payload->>'created_at')::timestamptz IS NOT DISTINCT FROM created_at
);
ALTER TABLE platform_content.live_operation ADD CONSTRAINT live_operation_payload_columns CHECK (
    (payload->>'id')::uuid IS NOT DISTINCT FROM id
    AND (payload->>'target_id')::uuid IS NOT DISTINCT FROM target_id
    AND (payload->>'state_revision')::integer IS NOT DISTINCT FROM state_revision
    AND (payload->>'generation_id')::uuid IS NOT DISTINCT FROM generation_id
    AND (payload->>'attempt_id')::uuid IS NOT DISTINCT FROM attempt_id
    AND (payload->>'fence')::uuid IS NOT DISTINCT FROM fence
    AND (payload->>'kind')::text IS NOT DISTINCT FROM kind
    AND (payload->>'source_id')::uuid IS NOT DISTINCT FROM source_id
    AND (payload->>'request_digest')::text IS NOT DISTINCT FROM request_digest
    AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
    AND (payload->>'trace_id')::uuid IS NOT DISTINCT FROM trace_id
    AND (payload->>'created_at')::timestamptz IS NOT DISTINCT FROM created_at
);
ALTER TABLE platform_content.live_operation_result ADD CONSTRAINT live_operation_result_payload_columns CHECK (
    (payload->>'operation_id')::uuid IS NOT DISTINCT FROM operation_id
    AND (payload->>'disposition')::text IS NOT DISTINCT FROM disposition
    AND (payload->>'response_digest')::text IS NOT DISTINCT FROM response_digest
    AND (payload->>'dataset_id')::text IS NOT DISTINCT FROM dataset_id
    AND (payload->>'document_id')::text IS NOT DISTINCT FROM document_id
);
ALTER TABLE platform_content.live_completion ADD CONSTRAINT live_completion_payload_columns CHECK (
    (payload->>'id')::uuid IS NOT DISTINCT FROM id
    AND (payload->>'target_id')::uuid IS NOT DISTINCT FROM target_id
    AND (payload->>'state_revision')::integer IS NOT DISTINCT FROM state_revision
    AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
    AND (payload->>'trace_id')::uuid IS NOT DISTINCT FROM trace_id
    AND (payload->>'created_at')::timestamptz IS NOT DISTINCT FROM created_at
);
ALTER TABLE platform_content.live_publication ADD CONSTRAINT live_publication_payload_columns CHECK (
    (payload->>'id')::uuid IS NOT DISTINCT FROM id
    AND (payload->>'asset_id')::uuid IS NOT DISTINCT FROM asset_id
    AND (payload->>'source_revision')::integer IS NOT DISTINCT FROM source_revision
    AND (payload->>'generation_id')::uuid IS NOT DISTINCT FROM generation_id
    AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
    AND (payload->>'trace_id')::uuid IS NOT DISTINCT FROM trace_id
    AND (payload->>'command_key')::uuid IS NOT DISTINCT FROM command_key
    AND (payload->>'request_digest')::text IS NOT DISTINCT FROM request_digest
    AND (payload->>'created_at')::timestamptz IS NOT DISTINCT FROM created_at
);
ALTER TABLE platform_content.live_qualification ADD CONSTRAINT live_qualification_time_payload CHECK (
    (payload#>>'{material,issued_at}')::timestamptz IS NOT DISTINCT FROM issued_at
    AND (payload#>>'{material,expires_at}')::timestamptz IS NOT DISTINCT FROM expires_at
);
ALTER TABLE platform_content.live_operation ADD CONSTRAINT live_operation_qualification_payload CHECK (
    (payload#>>'{qualification,id}')::uuid IS NOT DISTINCT FROM qualification_id
    AND (payload#>>'{qualification,revision}')::integer IS NOT DISTINCT FROM 1
);
ALTER TABLE platform_content.live_completion ADD CONSTRAINT live_completion_generation_payload CHECK (
    (payload#>>'{material,generation_id}')::uuid IS NOT DISTINCT FROM generation_id
);

CREATE FUNCTION platform_content.guard_live_qualification() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE g platform_content.configured_generation; config jsonb;
BEGIN
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    SELECT configuration INTO STRICT config FROM platform_content.configuration_snapshot
      WHERE id=g.configuration_id AND revision=g.configuration_revision;
    IF (NEW.payload#>>'{material,asset_id}')::uuid IS DISTINCT FROM g.asset_id
       OR (NEW.payload#>>'{material,source_revision}')::integer IS DISTINCT FROM g.source_revision
       OR NEW.payload#>>'{material,source_digest}' IS DISTINCT FROM g.source_digest
       OR NEW.payload#>>'{material,configuration_digest}' IS DISTINCT FROM g.configuration_digest
       OR NEW.payload#>'{material,processing}' IS DISTINCT FROM config->'processing'
       OR NEW.payload#>'{material,embedding,model}' IS DISTINCT FROM config->'embedding'
       OR NEW.payload#>'{material,egress}' IS DISTINCT FROM config->'egress'
       OR NEW.payload#>>'{material,profile,id}' IS DISTINCT FROM config#>>'{engine,id}'
       OR NEW.payload#>>'{material,profile,revision}' IS DISTINCT FROM config#>>'{engine,revision}'
       OR NEW.payload#>'{material,reranker}' IS DISTINCT FROM 'null'::jsonb
       OR NEW.issued_at>clock_timestamp() OR NEW.expires_at<=clock_timestamp() THEN
        RAISE EXCEPTION 'invalid live qualification';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_qualification BEFORE INSERT ON platform_content.live_qualification
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_qualification();

CREATE FUNCTION platform_content.guard_live_admission() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE j jsonb; q platform_content.live_qualification;
BEGIN
    SELECT state INTO STRICT j FROM platform_content.processing_journal
      WHERE intent_id=NEW.target_id AND state_revision=NEW.state_revision;
    SELECT * INTO STRICT q FROM platform_content.live_qualification WHERE id=NEW.qualification_id;
    IF (j->>'generation_id')::uuid IS DISTINCT FROM q.generation_id
       OR q.issued_at>clock_timestamp() OR q.expires_at<=clock_timestamp()
       OR EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation WHERE qualification_id=q.id) THEN
        RAISE EXCEPTION 'invalid live admission';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_admission BEFORE INSERT ON platform_content.live_processing_admission
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_admission();

CREATE FUNCTION platform_content.guard_live_operation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE j jsonb; q platform_content.live_qualification; g platform_content.configured_generation;
BEGIN
    SELECT state INTO STRICT j FROM platform_content.processing_journal
      WHERE intent_id=NEW.target_id AND state_revision=NEW.state_revision;
    SELECT * INTO STRICT q FROM platform_content.live_qualification WHERE id=NEW.qualification_id;
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    IF j->>'state' IS DISTINCT FROM 'dispatching'
       OR (j->>'generation_id')::uuid IS DISTINCT FROM NEW.generation_id
       OR (j->>'attempt_id')::uuid IS DISTINCT FROM NEW.attempt_id
       OR (j->>'fence')::uuid IS DISTINCT FROM NEW.fence
       OR (j->>'cancel_requested')::boolean IS DISTINCT FROM false
       OR j->>'lease_until' IS NULL OR (j->>'lease_until')::timestamptz<=clock_timestamp()
       OR NEW.state_revision<>(SELECT max(state_revision) FROM platform_content.processing_journal WHERE intent_id=NEW.target_id)
       OR q.issued_at>clock_timestamp() OR q.expires_at<=clock_timestamp()
       OR NEW.payload#>>'{qualification,sha256}' IS DISTINCT FROM q.digest
       OR NOT EXISTS(SELECT 1 FROM platform_content.live_processing_admission
         WHERE target_id=NEW.target_id AND state_revision=NEW.state_revision AND qualification_id=q.id)
       OR EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation WHERE qualification_id=q.id)
       OR (NEW.source_id IS NOT NULL AND NOT EXISTS(
           SELECT 1 FROM platform_content.source WHERE id=NEW.source_id
             AND asset_id=g.asset_id AND revision=g.source_revision)) THEN
        RAISE EXCEPTION 'invalid live operation correlation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_operation BEFORE INSERT ON platform_content.live_operation
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_operation();

CREATE FUNCTION platform_content.guard_live_result() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o platform_content.live_operation; q platform_content.live_qualification; j jsonb;
BEGIN
    SELECT * INTO STRICT o FROM platform_content.live_operation WHERE id=NEW.operation_id;
    SELECT * INTO STRICT q FROM platform_content.live_qualification WHERE id=o.qualification_id;
    SELECT state INTO STRICT j FROM platform_content.processing_journal
      WHERE intent_id=o.target_id ORDER BY state_revision DESC LIMIT 1;
    IF (j->>'state_revision')::integer IS DISTINCT FROM o.state_revision
       OR j->>'state' IS DISTINCT FROM 'dispatching'
       OR j->>'lease_until' IS NULL OR (j->>'lease_until')::timestamptz<=clock_timestamp()
       OR q.expires_at<=clock_timestamp()
       OR EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation WHERE qualification_id=q.id)
       OR (NEW.disposition='acknowledged' AND (
          (o.kind='create_dataset' AND (NEW.dataset_id IS NULL OR NEW.document_id IS NOT NULL))
          OR (o.kind='upload_source' AND (NEW.dataset_id IS NULL OR NEW.document_id IS NULL
             OR NOT EXISTS(SELECT 1 FROM platform_content.live_operation c
               JOIN platform_content.live_operation_result r ON r.operation_id=c.id
               WHERE c.target_id=o.target_id AND c.attempt_id=o.attempt_id AND c.kind='create_dataset'
                 AND r.disposition='acknowledged' AND r.dataset_id=NEW.dataset_id)))
          OR (o.kind='parse_documents' AND (NEW.dataset_id IS NOT NULL OR NEW.document_id IS NOT NULL)))) THEN
        RAISE EXCEPTION 'invalid live result';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_result BEFORE INSERT ON platform_content.live_operation_result
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_result();

CREATE FUNCTION platform_content.guard_live_mapping() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o platform_content.live_operation; r platform_content.live_operation_result;
        g platform_content.configured_generation;
BEGIN
    SELECT * INTO STRICT o FROM platform_content.live_operation WHERE id=NEW.operation_id;
    SELECT * INTO STRICT r FROM platform_content.live_operation_result WHERE operation_id=NEW.operation_id;
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    IF o.kind<>'upload_source' OR o.generation_id<>NEW.generation_id OR o.source_id<>NEW.source_id
       OR r.disposition<>'acknowledged' OR r.dataset_id IS DISTINCT FROM NEW.dataset_id
       OR r.document_id IS DISTINCT FROM NEW.document_id
       OR NOT EXISTS(SELECT 1 FROM platform_content.source WHERE id=NEW.source_id
         AND asset_id=g.asset_id AND revision=g.source_revision AND file_id=NEW.file_id AND sha256=NEW.sha256)
       OR EXISTS(SELECT 1 FROM platform_content.live_engine_mapping
         WHERE generation_id=NEW.generation_id AND dataset_id<>NEW.dataset_id) THEN
        RAISE EXCEPTION 'invalid live mapping';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_mapping BEFORE INSERT ON platform_content.live_engine_mapping
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_mapping();

CREATE FUNCTION platform_content.guard_live_completion() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE j jsonb; g platform_content.configured_generation; q platform_content.live_qualification;
BEGIN
    SELECT state INTO STRICT j FROM platform_content.processing_journal
      WHERE intent_id=NEW.target_id AND state_revision=NEW.state_revision;
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    SELECT q0.* INTO STRICT q FROM platform_content.live_processing_admission a
      JOIN platform_content.live_qualification q0 ON q0.id=a.qualification_id
      WHERE a.target_id=NEW.target_id AND a.state_revision=NEW.state_revision;
    IF j->>'state' IS DISTINCT FROM 'complete'
       OR (j->>'generation_id')::uuid IS DISTINCT FROM NEW.generation_id
       OR (NEW.payload#>>'{material,attempt_id}')::uuid IS DISTINCT FROM (j->>'attempt_id')::uuid
       OR (NEW.payload#>>'{material,fence}')::uuid IS DISTINCT FROM (j->>'fence')::uuid
       OR NEW.payload#>>'{material,source_digest}' IS DISTINCT FROM g.source_digest
       OR NEW.payload#>>'{material,configuration_digest}' IS DISTINCT FROM g.configuration_digest
       OR (NEW.payload#>>'{material,qualification,id}')::uuid IS DISTINCT FROM q.id
       OR NEW.payload#>>'{material,qualification,sha256}' IS DISTINCT FROM q.digest
       OR NEW.actor_id IS DISTINCT FROM q.actor_id
       OR (SELECT count(*) FROM platform_content.live_engine_mapping WHERE generation_id=g.id)<>g.source_count
       OR NOT EXISTS(SELECT 1 FROM platform_content.live_operation o
         JOIN platform_content.live_operation_result r ON r.operation_id=o.id
         WHERE o.target_id=NEW.target_id AND o.generation_id=NEW.generation_id
           AND o.attempt_id=(j->>'attempt_id')::uuid AND o.fence=(j->>'fence')::uuid
           AND o.kind='parse_documents' AND r.disposition='acknowledged') THEN
        RAISE EXCEPTION 'invalid live completion';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_completion BEFORE INSERT ON platform_content.live_completion
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_completion();

CREATE FUNCTION platform_content.guard_live_publication() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE g platform_content.configured_generation; a platform_content.asset; q platform_content.live_qualification; c platform_content.live_completion;
BEGIN
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    SELECT * INTO STRICT a FROM platform_content.asset WHERE id=NEW.asset_id;
    SELECT * INTO STRICT q FROM platform_content.live_qualification WHERE id=NEW.qualification_id;
    SELECT * INTO STRICT c FROM platform_content.live_completion WHERE id=NEW.completion_id;
    IF a.disabled OR a.environment<>'TEST' OR a.revision<>NEW.source_revision
       OR g.asset_id<>NEW.asset_id OR g.source_revision<>NEW.source_revision
       OR (NEW.payload->>'asset_id')::uuid IS DISTINCT FROM NEW.asset_id
       OR (NEW.payload->>'source_revision')::integer IS DISTINCT FROM NEW.source_revision
       OR (NEW.payload->>'generation_id')::uuid IS DISTINCT FROM NEW.generation_id
       OR NEW.payload->>'source_digest' IS DISTINCT FROM g.source_digest
       OR NEW.payload->'sources' IS DISTINCT FROM (SELECT jsonb_agg(jsonb_build_object(
           'id',id,'file_id',file_id,'sha256',sha256,'position',position,'label',label) ORDER BY position)
           FROM platform_content.source WHERE asset_id=g.asset_id AND revision=g.source_revision)
       OR (NEW.payload#>>'{completion,id}')::uuid IS DISTINCT FROM NEW.completion_id
       OR NEW.payload#>>'{completion,sha256}' IS DISTINCT FROM c.digest
       OR NEW.payload#>'{validation,completion}' IS DISTINCT FROM NEW.payload->'completion'
       OR NEW.payload#>>'{validation,generation_id}' IS DISTINCT FROM NEW.generation_id::text
       OR NEW.payload#>>'{validation,source_digest}' IS DISTINCT FROM g.source_digest
       OR (NEW.payload#>>'{qualification,id}')::uuid IS DISTINCT FROM q.id
       OR NEW.payload#>>'{qualification,sha256}' IS DISTINCT FROM q.digest
       OR q.expires_at<=clock_timestamp()
       OR EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation WHERE qualification_id=q.id) THEN
        RAISE EXCEPTION 'invalid live publication';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_publication BEFORE INSERT ON platform_content.live_publication
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_publication();


-- D1 explicit requests are immutable; claims/results add facts, not another processing state machine.
CREATE TABLE platform_content.live_command (
    id uuid PRIMARY KEY,
    asset_id uuid NOT NULL REFERENCES platform_content.asset(id) ON DELETE RESTRICT,
    generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    operation text NOT NULL CHECK(operation IN ('retrieve','publish')),
    command_key uuid NOT NULL,
    request_digest text NOT NULL CHECK(request_digest ~ '^[0-9a-f]{64}$'),
    qualification_id uuid,
    payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    UNIQUE(asset_id,actor_id,command_key),
    FOREIGN KEY(qualification_id,generation_id,actor_id)
      REFERENCES platform_content.live_qualification(id,generation_id,actor_id) ON DELETE RESTRICT,
    CHECK(operation<>'publish' OR qualification_id IS NOT NULL),
    CHECK((payload->>'id')::uuid IS NOT DISTINCT FROM id
      AND (payload->>'asset_id')::uuid IS NOT DISTINCT FROM asset_id
      AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
      AND (payload->>'trace_id')::uuid IS NOT DISTINCT FROM trace_id
      AND (payload->>'qualification_id')::uuid IS NOT DISTINCT FROM qualification_id
      AND payload->>'request_digest' IS NOT DISTINCT FROM request_digest
      AND (payload->>'created_at')::timestamptz IS NOT DISTINCT FROM created_at
      AND payload#>>'{body,operation}' IS NOT DISTINCT FROM operation
      AND (payload#>>'{body,generation_id}')::uuid IS NOT DISTINCT FROM generation_id
      AND (payload#>>'{body,idempotency_key}')::uuid IS NOT DISTINCT FROM command_key)
);
CREATE TABLE platform_content.live_command_claim (
    command_id uuid PRIMARY KEY REFERENCES platform_content.live_command(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT
);
CREATE TABLE platform_content.live_command_result (
    command_id uuid PRIMARY KEY REFERENCES platform_content.live_command_claim(command_id) ON DELETE RESTRICT,
    payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT
);
CREATE FUNCTION platform_content.guard_live_command() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE g platform_content.configured_generation; a platform_content.asset; q platform_content.live_qualification;
BEGIN
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    SELECT * INTO STRICT a FROM platform_content.asset WHERE id=NEW.asset_id;
    IF NEW.payload - ARRAY['id','asset_id','actor_id','trace_id','body','request_digest',
          'qualification_id','created_at'] <> '{}'::jsonb
      OR (NEW.operation='retrieve' AND (NEW.payload->'body') - ARRAY[
          'operation','generation_id','query','limit','idempotency_key'] <> '{}'::jsonb)
      OR (NEW.operation='publish' AND (NEW.payload->'body') - ARRAY[
          'operation','generation_id','expected_revision','confirmed','idempotency_key'] <> '{}'::jsonb)
      OR g.asset_id<>NEW.asset_id OR g.source_revision<>a.revision OR a.disabled OR a.environment<>'TEST'
      OR (NEW.operation='publish' AND (NEW.payload#>'{body,confirmed}' IS DISTINCT FROM 'true'::jsonb
          OR (NEW.payload#>>'{body,expected_revision}')::integer IS DISTINCT FROM g.source_revision))
      OR (NEW.operation='retrieve' AND (jsonb_typeof(NEW.payload#>'{body,query}') IS DISTINCT FROM 'string'
          OR length(btrim(NEW.payload#>>'{body,query}')) NOT BETWEEN 1 AND 500
          OR jsonb_typeof(NEW.payload#>'{body,limit}') IS DISTINCT FROM 'number'
          OR (NEW.payload#>>'{body,limit}') !~ '^[1-9][0-9]*$'
          OR (NEW.payload#>>'{body,limit}')::integer NOT BETWEEN 1 AND 20)) THEN
       RAISE EXCEPTION 'invalid live command';
    END IF;
    IF NEW.qualification_id IS NOT NULL THEN
      SELECT * INTO STRICT q FROM platform_content.live_qualification WHERE id=NEW.qualification_id;
      IF q.expires_at<=clock_timestamp() OR EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation
        WHERE qualification_id=q.id) THEN RAISE EXCEPTION 'invalid live command qualification'; END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_command BEFORE INSERT ON platform_content.live_command
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_command();
CREATE FUNCTION platform_content.guard_live_command_result() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c platform_content.live_command; p platform_content.live_publication; item jsonb;
BEGIN
    SELECT * INTO STRICT c FROM platform_content.live_command WHERE id=NEW.command_id;
    IF NEW.payload - ARRAY['schema_version','id','asset_id','generation_id','operation',
          'idempotency_key','status','diagnostic_code','result'] <> '{}'::jsonb
      OR NEW.payload->>'schema_version' IS DISTINCT FROM 'content-live/1'
      OR (NEW.payload->>'id')::uuid IS DISTINCT FROM c.id
      OR (NEW.payload->>'asset_id')::uuid IS DISTINCT FROM c.asset_id
      OR (NEW.payload->>'generation_id')::uuid IS DISTINCT FROM c.generation_id
      OR NEW.payload->>'operation' IS DISTINCT FROM c.operation
      OR (NEW.payload->>'idempotency_key')::uuid IS DISTINCT FROM c.command_key
      OR NEW.payload->>'status' IS NULL
      OR NEW.payload->>'status' NOT IN ('completed','blocked','pending_verification') THEN
        RAISE EXCEPTION 'invalid live command result';
    END IF;
    IF NEW.payload->>'status'='completed' THEN
      IF NEW.payload->'diagnostic_code' IS DISTINCT FROM 'null'::jsonb
         OR jsonb_typeof(NEW.payload->'result') IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'invalid live command result shape';
      END IF;
      IF c.qualification_id IS NOT NULL AND NOT EXISTS(SELECT 1
          FROM platform_content.live_qualification q WHERE q.id=c.qualification_id
            AND q.expires_at>clock_timestamp() AND NOT EXISTS(SELECT 1
              FROM platform_content.live_qualification_revocation r WHERE r.qualification_id=q.id)) THEN
        RAISE EXCEPTION 'expired live command result qualification';
      END IF;
      IF c.operation='retrieve' THEN
        IF (NEW.payload->'result') - ARRAY['retrieval'] <> '{}'::jsonb
          OR (NEW.payload#>'{result,retrieval}') - ARRAY[
            'generation_id','passages','published','runtime_eligible'] <> '{}'::jsonb
          OR (NEW.payload#>>'{result,retrieval,generation_id}')::uuid IS DISTINCT FROM c.generation_id
          OR NEW.payload#>'{result,retrieval,published}' IS DISTINCT FROM 'false'::jsonb
          OR NEW.payload#>'{result,retrieval,runtime_eligible}' IS DISTINCT FROM 'false'::jsonb
          OR jsonb_typeof(NEW.payload#>'{result,retrieval,passages}') IS DISTINCT FROM 'array'
          OR jsonb_array_length(NEW.payload#>'{result,retrieval,passages}')>20 THEN
          RAISE EXCEPTION 'invalid live retrieval result';
        END IF;
        FOR item IN SELECT jsonb_array_elements(NEW.payload#>'{result,retrieval,passages}') LOOP
          IF item - ARRAY['reference','source_id','file_id','sha256','text','provenance'] <> '{}'::jsonb
             OR item->>'provenance' IS DISTINCT FROM 'engine_extracted_unverified'
             OR item->>'reference' IS NULL OR item->>'reference' !~ '^[0-9a-f]{64}$'
             OR jsonb_typeof(item->'text') IS DISTINCT FROM 'string'
             OR length(item->>'text') NOT BETWEEN 1 AND 16000
             OR c.qualification_id IS NULL OR NOT EXISTS(SELECT 1 FROM platform_content.configured_generation g
             JOIN platform_content.source s ON s.asset_id=g.asset_id AND s.revision=g.source_revision
             WHERE g.id=c.generation_id AND s.id=(item->>'source_id')::uuid
               AND s.file_id=(item->>'file_id')::uuid AND s.sha256=item->>'sha256') THEN
             RAISE EXCEPTION 'foreign live retrieval passage';
          END IF;
        END LOOP;
      ELSE
        SELECT * INTO STRICT p FROM platform_content.live_publication
          WHERE id=(NEW.payload#>>'{result,publication,id}')::uuid;
        IF (NEW.payload->'result') - ARRAY['publication'] <> '{}'::jsonb
          OR (NEW.payload#>'{result,publication}') - ARRAY[
            'id','asset_id','source_revision','generation_id','source_digest'] <> '{}'::jsonb
          OR p.asset_id<>c.asset_id OR p.generation_id<>c.generation_id OR p.actor_id<>c.actor_id
          OR p.command_key<>c.command_key
          OR NEW.payload#>>'{result,publication,asset_id}' IS DISTINCT FROM p.asset_id::text
          OR NEW.payload#>>'{result,publication,generation_id}' IS DISTINCT FROM p.generation_id::text
          OR (NEW.payload#>>'{result,publication,source_revision}')::integer IS DISTINCT FROM p.source_revision
          OR NEW.payload#>>'{result,publication,source_digest}' IS DISTINCT FROM p.payload->>'source_digest' THEN
          RAISE EXCEPTION 'foreign live publication result';
        END IF;
      END IF;
    ELSIF NEW.payload->'result' IS DISTINCT FROM 'null'::jsonb
       OR NEW.payload->>'diagnostic_code' IS NULL OR NEW.payload->>'diagnostic_code' NOT IN
       ('live_execution_unavailable','live_authority_changed','live_evidence_changed',
        'live_response_unverified','live_publication_conflict','live_dispatch_unknown') THEN
       RAISE EXCEPTION 'invalid live command diagnostic';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_live_command_result BEFORE INSERT ON platform_content.live_command_result
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_command_result();

DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY['live_qualification','live_qualification_revocation','live_processing_admission',
       'live_operation','live_operation_result','live_engine_mapping','live_completion','live_publication',
       'live_command','live_command_claim','live_command_result'] LOOP
        EXECUTE format('CREATE TRIGGER immutable_%I BEFORE UPDATE OR DELETE ON platform_content.%I '
          'FOR EACH ROW EXECUTE FUNCTION platform_content.immutable()',t,t);
    END LOOP;
END $$;
