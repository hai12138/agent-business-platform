-- Approved CR-S6-LOCAL-MODEL-001: TEST credential metadata only; no secrets or grants.
-- Explicit isolated migration. 0060 is reserved for the unapplied notification Runtime draft.
CREATE SCHEMA platform_model_credentials;

CREATE TABLE platform_model_credentials.owner (
    registry_id uuid PRIMARY KEY
        REFERENCES platform_model_governance.registry(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    current_revision bigint NOT NULL CHECK (current_revision > 1),
    created_at timestamptz NOT NULL,
    UNIQUE (registry_id, owner_id)
);

CREATE TABLE platform_model_credentials.generation (
    generation uuid PRIMARY KEY,
    registry_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    session_id uuid NOT NULL,
    provider text NOT NULL CHECK (length(provider) BETWEEN 1 AND 80),
    model_id text NOT NULL CHECK (length(model_id) BETWEEN 1 AND 200),
    endpoint text NOT NULL CHECK (length(endpoint) BETWEEN 1 AND 2048),
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL CHECK (expires_at > created_at),
    provision_revision bigint NOT NULL CHECK (provision_revision > 1),
    UNIQUE (registry_id, generation),
    UNIQUE (registry_id, generation, owner_id),
    UNIQUE (registry_id, provision_revision),
    FOREIGN KEY (registry_id, owner_id)
        REFERENCES platform_model_credentials.owner(registry_id, owner_id) ON DELETE RESTRICT,
    FOREIGN KEY (registry_id, provision_revision)
        REFERENCES platform_model_governance.registry_revision(aggregate_id, revision)
        ON DELETE RESTRICT
);

CREATE TABLE platform_model_credentials.binding_revision (
    registry_id uuid NOT NULL,
    registry_revision bigint NOT NULL CHECK (registry_revision > 1),
    generation uuid NOT NULL,
    revoked boolean NOT NULL,
    actor_id uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    reason text NOT NULL,
    changed_at timestamptz NOT NULL,
    PRIMARY KEY (registry_id, registry_revision),
    UNIQUE (registry_id, registry_revision, generation),
    FOREIGN KEY (registry_id, generation, actor_id)
        REFERENCES platform_model_credentials.generation(registry_id, generation, owner_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (registry_id, registry_revision)
        REFERENCES platform_model_governance.registry_revision(aggregate_id, revision)
        ON DELETE RESTRICT,
    CHECK ((revoked AND reason IS NOT DISTINCT FROM 'TEST credential revoked')
        OR (NOT revoked AND reason IS NOT DISTINCT FROM 'TEST credential provisioned'))
);
CREATE UNIQUE INDEX one_provision_per_generation
    ON platform_model_credentials.binding_revision(generation) WHERE NOT revoked;
CREATE UNIQUE INDEX one_revocation_per_generation
    ON platform_model_credentials.binding_revision(generation) WHERE revoked;
ALTER TABLE platform_model_credentials.owner ADD CONSTRAINT owner_current_revision
    FOREIGN KEY (registry_id, current_revision)
    REFERENCES platform_model_credentials.binding_revision(registry_id, registry_revision)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE platform_model_credentials.connection_test (
    id uuid PRIMARY KEY,
    registry_id uuid NOT NULL,
    registry_revision bigint NOT NULL CHECK (registry_revision > 1),
    generation uuid NOT NULL,
    owner_id uuid NOT NULL,
    status text NOT NULL CHECK (status IN ('accepted','unknown','passed','failed','blocked')),
    evidence_kind text CHECK (evidence_kind IS NULL
        OR evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'),
    code text CHECK (code IS NULL OR code IN
        ('connection_test_denied','connection_test_failed','connection_test_unknown')),
    attempt_count smallint NOT NULL CHECK (attempt_count IN (0,1)),
    created_at timestamptz NOT NULL,
    completed_at timestamptz CHECK (completed_at IS NULL OR completed_at >= created_at),
    revision bigint NOT NULL CHECK (revision > 0),
    FOREIGN KEY (registry_id, registry_revision, generation)
        REFERENCES platform_model_credentials.binding_revision
        (registry_id, registry_revision, generation) ON DELETE RESTRICT,
    FOREIGN KEY (registry_id, generation, owner_id)
        REFERENCES platform_model_credentials.generation(registry_id, generation, owner_id)
        ON DELETE RESTRICT,
    CHECK ((
        (status='accepted' AND attempt_count=0 AND evidence_kind IS NULL
            AND completed_at IS NULL AND code IS NULL)
        OR (status='unknown' AND attempt_count=1 AND evidence_kind IS NULL
            AND ((completed_at IS NULL AND code IS NULL)
                OR (completed_at IS NOT NULL
                    AND code IS NOT DISTINCT FROM 'connection_test_unknown')))
        OR (status='passed' AND attempt_count=1 AND code IS NULL
            AND evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'
            AND completed_at IS NOT NULL)
        OR (status='failed' AND attempt_count=1
            AND code IS NOT DISTINCT FROM 'connection_test_failed'
            AND evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'
            AND completed_at IS NOT NULL)
        OR (status='blocked' AND code IS NOT DISTINCT FROM 'connection_test_denied'
            AND evidence_kind IS NULL AND completed_at IS NOT NULL)
    ) IS TRUE)
);

CREATE TABLE platform_model_credentials.test_revision (
    test_id uuid NOT NULL REFERENCES platform_model_credentials.connection_test(id)
        ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision > 0),
    status text NOT NULL CHECK (status IN ('accepted','unknown','passed','failed','blocked')),
    evidence_kind text CHECK (evidence_kind IS NULL
        OR evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'),
    code text CHECK (code IS NULL OR code IN
        ('connection_test_denied','connection_test_failed','connection_test_unknown')),
    attempt_count smallint NOT NULL CHECK (attempt_count IN (0,1)),
    completed_at timestamptz,
    trace_id uuid NOT NULL,
    changed_at timestamptz NOT NULL,
    PRIMARY KEY (test_id, revision),
    CHECK ((
        (status='accepted' AND attempt_count=0 AND evidence_kind IS NULL
            AND completed_at IS NULL AND code IS NULL)
        OR (status='unknown' AND attempt_count=1 AND evidence_kind IS NULL
            AND ((completed_at IS NULL AND code IS NULL)
                OR (completed_at IS NOT NULL
                    AND code IS NOT DISTINCT FROM 'connection_test_unknown')))
        OR (status='passed' AND attempt_count=1 AND code IS NULL
            AND evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'
            AND completed_at IS NOT NULL)
        OR (status='failed' AND attempt_count=1
            AND code IS NOT DISTINCT FROM 'connection_test_failed'
            AND evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'
            AND completed_at IS NOT NULL)
        OR (status='blocked' AND code IS NOT DISTINCT FROM 'connection_test_denied'
            AND evidence_kind IS NULL AND completed_at IS NOT NULL)
    ) IS TRUE)
);
ALTER TABLE platform_model_credentials.connection_test ADD CONSTRAINT test_current_revision
    FOREIGN KEY (id, revision) REFERENCES platform_model_credentials.test_revision(test_id, revision)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE platform_model_credentials.command_receipt (
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    idempotency_key uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('provision','revoke','test')),
    registry_id uuid NOT NULL,
    expected_revision bigint NOT NULL CHECK (expected_revision > 0),
    generation uuid NOT NULL,
    registry_revision bigint NOT NULL CHECK (registry_revision > 1),
    reason text CHECK (reason IS NULL
        OR reason IN ('TEST credential provisioned','TEST credential revoked')),
    test_id uuid REFERENCES platform_model_credentials.connection_test(id) ON DELETE RESTRICT,
    PRIMARY KEY (actor_id, idempotency_key),
    FOREIGN KEY (registry_id, registry_revision, generation)
        REFERENCES platform_model_credentials.binding_revision
        (registry_id, registry_revision, generation) ON DELETE RESTRICT,
    FOREIGN KEY (registry_id, generation, actor_id)
        REFERENCES platform_model_credentials.generation(registry_id, generation, owner_id)
        ON DELETE RESTRICT,
    CHECK ((
        (operation='provision' AND test_id IS NULL
            AND reason IS NOT DISTINCT FROM 'TEST credential provisioned'
            AND registry_revision=expected_revision+1)
        OR (operation='revoke' AND test_id IS NULL
            AND reason IS NOT DISTINCT FROM 'TEST credential revoked'
            AND registry_revision=expected_revision+1)
        OR (operation='test' AND test_id IS NOT NULL AND reason IS NULL
            AND registry_revision=expected_revision)
    ) IS TRUE)
);
CREATE UNIQUE INDEX one_credential_command
    ON platform_model_credentials.command_receipt(registry_id, registry_revision)
    WHERE operation IN ('provision','revoke');
CREATE UNIQUE INDEX one_test_command
    ON platform_model_credentials.command_receipt(test_id) WHERE operation='test';

CREATE TABLE platform_model_credentials.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    source_type text NOT NULL CHECK (source_type IN ('credential','test')),
    source_id uuid NOT NULL,
    source_revision bigint NOT NULL CHECK (source_revision > 0),
    registry_id uuid NOT NULL,
    registry_revision bigint NOT NULL CHECK (registry_revision > 1),
    generation uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN
        ('provision','revoke','test.accepted','test.unknown','test.passed','test.failed','test.blocked')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (source_type, source_id, source_revision),
    FOREIGN KEY (registry_id, registry_revision, generation)
        REFERENCES platform_model_credentials.binding_revision
        (registry_id, registry_revision, generation) ON DELETE RESTRICT,
    FOREIGN KEY (registry_id, generation, actor_id)
        REFERENCES platform_model_credentials.generation(registry_id, generation, owner_id)
        ON DELETE RESTRICT,
    CHECK ((payload=jsonb_build_object(
        'schema','model-credentials.v1','id',id,'source_type',source_type,
        'source_id',source_id,'source_revision',source_revision,'registry_id',registry_id,
        'registry_revision',registry_revision,'generation',generation,'operation',operation,
        'actor_id',actor_id,'trace_id',trace_id)) IS TRUE),
    CHECK ((source_type='credential' AND source_id=registry_id
        AND source_revision=registry_revision AND operation IN ('provision','revoke'))
        OR (source_type='test' AND operation LIKE 'test.%'))
);

CREATE FUNCTION platform_model_credentials.immutable() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    RAISE EXCEPTION 'credential history is immutable' USING ERRCODE='23514';
END; $$;

CREATE FUNCTION platform_model_credentials.owner_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE target record; BEGIN
    SELECT environment,revision INTO target FROM platform_model_governance.registry
        WHERE id=NEW.registry_id;
    IF target.environment IS DISTINCT FROM 'TEST'
        OR target.revision IS DISTINCT FROM NEW.current_revision THEN
        RAISE EXCEPTION 'credential current TEST registry required' USING ERRCODE='23514';
    END IF;
    IF TG_OP='UPDATE' AND (NEW.registry_id<>OLD.registry_id OR NEW.owner_id<>OLD.owner_id
        OR NEW.created_at<>OLD.created_at OR NEW.current_revision<=OLD.current_revision) THEN
        RAISE EXCEPTION 'credential owner immutable' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.generation_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; head record; BEGIN
    SELECT configuration,actor_id INTO source FROM platform_model_governance.registry_revision
        WHERE aggregate_id=NEW.registry_id AND revision=NEW.provision_revision;
    SELECT current_revision INTO head FROM platform_model_credentials.owner
        WHERE registry_id=NEW.registry_id AND owner_id=NEW.owner_id;
    IF source.actor_id IS DISTINCT FROM NEW.owner_id
        OR head.current_revision IS DISTINCT FROM NEW.provision_revision
        OR source.configuration->>'environment' IS DISTINCT FROM 'TEST'
        OR source.configuration->>'provider' IS DISTINCT FROM NEW.provider
        OR source.configuration->>'model_id' IS DISTINCT FROM NEW.model_id
        OR source.configuration->>'endpoint' IS DISTINCT FROM NEW.endpoint
        OR source.configuration->>'credential_reference' IS DISTINCT FROM
            'credential://test-memory/'||NEW.session_id||'/'||NEW.generation THEN
        RAISE EXCEPTION 'credential generation source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.binding_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; material record; head record; prior record;
    previous_registry record; BEGIN
    SELECT * INTO source FROM platform_model_governance.registry_revision
        WHERE aggregate_id=NEW.registry_id AND revision=NEW.registry_revision;
    SELECT * INTO material FROM platform_model_credentials.generation
        WHERE registry_id=NEW.registry_id AND generation=NEW.generation;
    SELECT * INTO head FROM platform_model_credentials.owner WHERE registry_id=NEW.registry_id;
    SELECT * INTO prior FROM platform_model_credentials.binding_revision
        WHERE registry_id=NEW.registry_id ORDER BY registry_revision DESC LIMIT 1;
    SELECT configuration INTO previous_registry FROM platform_model_governance.registry_revision
        WHERE aggregate_id=NEW.registry_id AND revision=NEW.registry_revision-1;
    IF head.current_revision IS DISTINCT FROM NEW.registry_revision
        OR source.actor_id IS DISTINCT FROM NEW.actor_id
        OR source.trace_id IS DISTINCT FROM NEW.trace_id
        OR source.created_at IS DISTINCT FROM NEW.changed_at
        OR source.reason IS DISTINCT FROM NEW.reason
        OR (NOT NEW.revoked AND source.configuration->>'credential_reference' IS DISTINCT FROM
            'credential://test-memory/'||material.session_id||'/'||NEW.generation)
        OR (NOT NEW.revoked AND material.provision_revision<>NEW.registry_revision)
        OR (NEW.revoked AND (prior.generation IS DISTINCT FROM NEW.generation
            OR prior.revoked IS DISTINCT FROM false
            OR source.configuration IS DISTINCT FROM previous_registry.configuration)) THEN
        RAISE EXCEPTION 'credential binding source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.test_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE binding record; registry record; head record; BEGIN
    IF TG_OP='INSERT' THEN
        SELECT * INTO binding FROM platform_model_credentials.binding_revision
            WHERE registry_id=NEW.registry_id AND registry_revision=NEW.registry_revision;
        SELECT * INTO registry FROM platform_model_governance.registry WHERE id=NEW.registry_id;
        SELECT * INTO head FROM platform_model_credentials.owner WHERE registry_id=NEW.registry_id;
        IF NEW.revision<>1 OR NEW.status<>'accepted' OR NEW.attempt_count<>0
            OR registry.revision IS DISTINCT FROM NEW.registry_revision
            OR registry.disabled IS DISTINCT FROM false
            OR registry.environment IS DISTINCT FROM 'TEST'
            OR head.current_revision IS DISTINCT FROM NEW.registry_revision
            OR binding.revoked IS DISTINCT FROM false THEN
            RAISE EXCEPTION 'connection test source mismatch' USING ERRCODE='23514';
        END IF;
    ELSE
        IF (NEW.id,NEW.registry_id,NEW.registry_revision,NEW.generation,NEW.owner_id,NEW.created_at)
            IS DISTINCT FROM
            (OLD.id,OLD.registry_id,OLD.registry_revision,OLD.generation,OLD.owner_id,OLD.created_at)
            OR NEW.revision<>OLD.revision+1 OR OLD.completed_at IS NOT NULL
            OR NOT ((OLD.status='accepted' AND (
                (NEW.status='unknown' AND NEW.attempt_count=1 AND NEW.completed_at IS NULL)
                OR (NEW.status='blocked' AND NEW.attempt_count=0 AND NEW.completed_at IS NOT NULL)))
                OR (OLD.status='unknown' AND NEW.completed_at IS NOT NULL AND NEW.attempt_count=1
                    AND NEW.status IN ('unknown','passed','failed','blocked'))) THEN
            RAISE EXCEPTION 'connection test cannot replay' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.test_revision_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; BEGIN
    SELECT * INTO source FROM platform_model_credentials.connection_test WHERE id=NEW.test_id;
    IF (NEW.revision,NEW.status,NEW.evidence_kind,NEW.code,NEW.attempt_count,NEW.completed_at)
        IS DISTINCT FROM (source.revision,source.status,source.evidence_kind,source.code,
            source.attempt_count,source.completed_at) THEN
        RAISE EXCEPTION 'connection test revision source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.receipt_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; BEGIN
    IF NEW.operation='test' THEN
        SELECT * INTO source FROM platform_model_credentials.connection_test WHERE id=NEW.test_id;
        IF (NEW.registry_id,NEW.registry_revision,NEW.generation,NEW.actor_id) IS DISTINCT FROM
            (source.registry_id,source.registry_revision,source.generation,source.owner_id) THEN
            RAISE EXCEPTION 'connection receipt source mismatch' USING ERRCODE='23514';
        END IF;
    ELSE
        SELECT * INTO source FROM platform_model_credentials.binding_revision
            WHERE registry_id=NEW.registry_id AND registry_revision=NEW.registry_revision;
        IF (NEW.generation,NEW.actor_id,NEW.reason,NEW.operation='revoke') IS DISTINCT FROM
            (source.generation,source.actor_id,source.reason,source.revoked) THEN
            RAISE EXCEPTION 'credential receipt source mismatch' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.event_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; test record; BEGIN
    IF NEW.source_type='credential' THEN
        SELECT * INTO source FROM platform_model_credentials.binding_revision
            WHERE registry_id=NEW.source_id AND registry_revision=NEW.source_revision;
        IF (NEW.generation,NEW.actor_id,NEW.trace_id,NEW.occurred_at,NEW.operation='revoke')
            IS DISTINCT FROM
            (source.generation,source.actor_id,source.trace_id,source.changed_at,source.revoked) THEN
            RAISE EXCEPTION 'credential event source mismatch' USING ERRCODE='23514';
        END IF;
    ELSE
        SELECT * INTO test FROM platform_model_credentials.connection_test WHERE id=NEW.source_id;
        SELECT * INTO source FROM platform_model_credentials.test_revision
            WHERE test_id=NEW.source_id AND revision=NEW.source_revision;
        IF (NEW.registry_id,NEW.registry_revision,NEW.generation,NEW.actor_id,
            NEW.trace_id,NEW.occurred_at,NEW.operation) IS DISTINCT FROM
            (test.registry_id,test.registry_revision,test.generation,test.owner_id,
                source.trace_id,source.changed_at,'test.'||source.status) THEN
            RAISE EXCEPTION 'connection event source mismatch' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_model_credentials.atomic_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE present boolean; BEGIN
    IF TG_TABLE_NAME='binding_revision' THEN
        SELECT EXISTS (SELECT FROM platform_model_credentials.outbox
            WHERE source_type='credential' AND source_id=NEW.registry_id
                AND source_revision=NEW.registry_revision) AND EXISTS (
            SELECT FROM platform_model_credentials.command_receipt WHERE registry_id=NEW.registry_id
                AND registry_revision=NEW.registry_revision AND operation IN ('provision','revoke'))
            INTO present;
    ELSE
        SELECT EXISTS (SELECT FROM platform_model_credentials.outbox
            WHERE source_type='test' AND source_id=NEW.test_id AND source_revision=NEW.revision)
            AND EXISTS (SELECT FROM platform_model_credentials.command_receipt
                WHERE test_id=NEW.test_id AND operation='test') INTO present;
    END IF;
    IF present IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'credential atomic journal incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END; $$;

CREATE TRIGGER owner_source BEFORE INSERT OR UPDATE ON platform_model_credentials.owner
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.owner_guard();
CREATE TRIGGER owner_no_delete BEFORE DELETE ON platform_model_credentials.owner
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER generation_source BEFORE INSERT ON platform_model_credentials.generation
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.generation_guard();
CREATE TRIGGER generation_immutable BEFORE UPDATE OR DELETE ON platform_model_credentials.generation
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER binding_source BEFORE INSERT ON platform_model_credentials.binding_revision
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.binding_guard();
CREATE TRIGGER binding_immutable BEFORE UPDATE OR DELETE ON platform_model_credentials.binding_revision
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE CONSTRAINT TRIGGER binding_atomic AFTER INSERT ON platform_model_credentials.binding_revision
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION platform_model_credentials.atomic_guard();
CREATE TRIGGER test_source BEFORE INSERT OR UPDATE ON platform_model_credentials.connection_test
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.test_guard();
CREATE TRIGGER test_no_delete BEFORE DELETE ON platform_model_credentials.connection_test
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER test_revision_source BEFORE INSERT ON platform_model_credentials.test_revision
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.test_revision_guard();
CREATE TRIGGER test_revision_immutable BEFORE UPDATE OR DELETE ON platform_model_credentials.test_revision
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE CONSTRAINT TRIGGER test_atomic AFTER INSERT ON platform_model_credentials.test_revision
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION platform_model_credentials.atomic_guard();
CREATE TRIGGER receipt_source BEFORE INSERT ON platform_model_credentials.command_receipt
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.receipt_guard();
CREATE TRIGGER receipt_immutable BEFORE UPDATE OR DELETE ON platform_model_credentials.command_receipt
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER outbox_source BEFORE INSERT ON platform_model_credentials.outbox
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.event_guard();
CREATE TRIGGER outbox_immutable BEFORE UPDATE OR DELETE ON platform_model_credentials.outbox
    FOR EACH ROW EXECUTE FUNCTION platform_model_credentials.immutable();

-- No dispatch subscription is installed. Outbox facts are not delivery receipts.
-- Runtime availability is the intersection of committed metadata, current grants,
-- current registry reference and the owning process-memory session, never a DB boolean.

CREATE TRIGGER owner_no_truncate BEFORE TRUNCATE ON platform_model_credentials.owner
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER generation_no_truncate BEFORE TRUNCATE ON platform_model_credentials.generation
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER binding_revision_no_truncate BEFORE TRUNCATE ON platform_model_credentials.binding_revision
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER connection_test_no_truncate BEFORE TRUNCATE ON platform_model_credentials.connection_test
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER test_revision_no_truncate BEFORE TRUNCATE ON platform_model_credentials.test_revision
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER command_receipt_no_truncate BEFORE TRUNCATE ON platform_model_credentials.command_receipt
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
CREATE TRIGGER outbox_no_truncate BEFORE TRUNCATE ON platform_model_credentials.outbox
    FOR EACH STATEMENT EXECUTE FUNCTION platform_model_credentials.immutable();
