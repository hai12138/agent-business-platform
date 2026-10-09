-- Additive explicitly admitted Provider connection receipts; old rows are not rewritten.
ALTER TABLE platform_model_credentials.connection_test
    ADD COLUMN provider_admission_id uuid REFERENCES platform_provider_execution.admission(id) ON DELETE RESTRICT,
    ADD COLUMN provider_completion_id uuid REFERENCES platform_provider_execution.completion(claim_id) ON DELETE RESTRICT;
ALTER TABLE platform_model_credentials.test_revision
    ADD COLUMN provider_completion_id uuid REFERENCES platform_provider_execution.completion(claim_id) ON DELETE RESTRICT;
ALTER TABLE platform_model_credentials.connection_test
    DROP CONSTRAINT connection_test_evidence_kind_check,
    DROP CONSTRAINT connection_test_check1;
ALTER TABLE platform_model_credentials.connection_test
    ADD CONSTRAINT connection_test_evidence_kind_check CHECK (evidence_kind IS NULL OR evidence_kind IN ('synthetic_transport','real_provider')),
    ADD CONSTRAINT connection_test_check1 CHECK ((
        (status='accepted' AND attempt_count=0 AND evidence_kind IS NULL
            AND completed_at IS NULL AND code IS NULL)
        OR (status='unknown' AND attempt_count=1 AND evidence_kind IS NULL
            AND ((completed_at IS NULL AND code IS NULL)
                OR (completed_at IS NOT NULL
                    AND code IS NOT DISTINCT FROM 'connection_test_unknown')))
        OR (status='passed' AND attempt_count=1 AND code IS NULL
            AND evidence_kind IN ('synthetic_transport','real_provider')
            AND completed_at IS NOT NULL)
        OR (status='failed' AND attempt_count=1
            AND code IS NOT DISTINCT FROM 'connection_test_failed'
            AND evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'
            AND completed_at IS NOT NULL)
        OR (status='blocked' AND code IS NOT DISTINCT FROM 'connection_test_denied'
            AND evidence_kind IS NULL AND completed_at IS NOT NULL)
    ) IS TRUE);
ALTER TABLE platform_model_credentials.connection_test ADD CONSTRAINT provider_completion_shape CHECK ((
    (provider_completion_id IS NULL AND evidence_kind IS DISTINCT FROM 'real_provider')
    OR (provider_completion_id=id AND status='passed' AND attempt_count=1
        AND evidence_kind IN ('real_provider','synthetic_transport')
        AND completed_at IS NOT NULL AND code IS NULL)) IS TRUE);
ALTER TABLE platform_model_credentials.test_revision
    DROP CONSTRAINT test_revision_evidence_kind_check,
    DROP CONSTRAINT test_revision_check;
ALTER TABLE platform_model_credentials.test_revision
    ADD CONSTRAINT test_revision_evidence_kind_check CHECK (evidence_kind IS NULL OR evidence_kind IN ('synthetic_transport','real_provider')),
    ADD CONSTRAINT test_revision_check CHECK ((
        (status='accepted' AND attempt_count=0 AND evidence_kind IS NULL
            AND completed_at IS NULL AND code IS NULL)
        OR (status='unknown' AND attempt_count=1 AND evidence_kind IS NULL
            AND ((completed_at IS NULL AND code IS NULL)
                OR (completed_at IS NOT NULL
                    AND code IS NOT DISTINCT FROM 'connection_test_unknown')))
        OR (status='passed' AND attempt_count=1 AND code IS NULL
            AND evidence_kind IN ('synthetic_transport','real_provider')
            AND completed_at IS NOT NULL)
        OR (status='failed' AND attempt_count=1
            AND code IS NOT DISTINCT FROM 'connection_test_failed'
            AND evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'
            AND completed_at IS NOT NULL)
        OR (status='blocked' AND code IS NOT DISTINCT FROM 'connection_test_denied'
            AND evidence_kind IS NULL AND completed_at IS NOT NULL)
    ) IS TRUE);
ALTER TABLE platform_model_credentials.test_revision ADD CONSTRAINT provider_completion_shape CHECK ((
    (provider_completion_id IS NULL AND evidence_kind IS DISTINCT FROM 'real_provider')
    OR (provider_completion_id=test_id AND status='passed' AND attempt_count=1
        AND evidence_kind IN ('real_provider','synthetic_transport')
        AND completed_at IS NOT NULL AND code IS NULL)) IS TRUE);
CREATE OR REPLACE FUNCTION platform_model_credentials.test_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE binding record; registry record; head record; admission record; receipt record; BEGIN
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
        IF (NEW.id,NEW.registry_id,NEW.registry_revision,NEW.generation,NEW.owner_id,NEW.created_at,NEW.provider_admission_id)
            IS DISTINCT FROM
            (OLD.id,OLD.registry_id,OLD.registry_revision,OLD.generation,OLD.owner_id,OLD.created_at,OLD.provider_admission_id)
            OR NEW.revision<>OLD.revision+1 OR OLD.completed_at IS NOT NULL
            OR NOT ((OLD.status='accepted' AND (
                (NEW.status='unknown' AND NEW.attempt_count=1 AND NEW.completed_at IS NULL)
                OR (NEW.status='blocked' AND NEW.attempt_count=0 AND NEW.completed_at IS NOT NULL)))
                OR (OLD.status='unknown' AND NEW.completed_at IS NOT NULL AND NEW.attempt_count=1
                    AND NEW.status IN ('unknown','passed','failed','blocked'))) THEN
            RAISE EXCEPTION 'connection test cannot replay' USING ERRCODE='23514';
        END IF;
    END IF;

    IF NEW.provider_admission_id IS NULL THEN
        IF NEW.provider_completion_id IS NOT NULL OR NEW.evidence_kind='real_provider' THEN
            RAISE EXCEPTION 'provider connection admission required' USING ERRCODE='23514';
        END IF;
    ELSE
        SELECT * INTO admission FROM platform_provider_execution.admission WHERE id=NEW.provider_admission_id;
        IF (admission.owner_id=NEW.owner_id AND admission.registry_id=NEW.registry_id
            AND admission.registry_revision=NEW.registry_revision AND admission.generation=NEW.generation
            AND admission.payload->>'business_id' IS NULL) IS NOT TRUE THEN
            RAISE EXCEPTION 'provider connection admission mismatch' USING ERRCODE='23514';
        END IF;
        IF TG_OP='INSERT' AND (admission.expires_at<=clock_timestamp()
            OR EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=admission.id)) THEN
            RAISE EXCEPTION 'provider connection admission unavailable' USING ERRCODE='23514';
        END IF;
        IF NEW.status='passed' THEN
            SELECT f.* INTO receipt FROM platform_provider_execution.completion f
                JOIN platform_provider_execution.claim q ON q.id=f.claim_id
                WHERE q.id=NEW.id AND q.source_id=NEW.id AND q.source='connection_test'
                AND q.admission_id=admission.id AND q.owner_id=NEW.owner_id AND q.business_id IS NULL
                AND q.context_hash='bc7e8751b2c9eea869ae0adc8e4a6e9923a706723cae307897a3d96053cedfb7' AND q.evidence_hash=admission.evidence_digest;
            IF (NEW.provider_completion_id=NEW.id AND receipt.status='passed'
                AND receipt.evidence_kind=NEW.evidence_kind) IS NOT TRUE THEN
                RAISE EXCEPTION 'provider connection receipt mismatch' USING ERRCODE='23514';
            END IF;
        ELSIF NEW.status='failed' OR NEW.provider_completion_id IS NOT NULL OR NEW.evidence_kind IS NOT NULL THEN
            RAISE EXCEPTION 'provider connection evidence unproven' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;

CREATE OR REPLACE FUNCTION platform_model_credentials.test_revision_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; BEGIN
    SELECT * INTO source FROM platform_model_credentials.connection_test WHERE id=NEW.test_id;
    IF (NEW.revision,NEW.status,NEW.evidence_kind,NEW.code,NEW.attempt_count,NEW.completed_at,NEW.provider_completion_id)
        IS DISTINCT FROM (source.revision,source.status,source.evidence_kind,source.code,
            source.attempt_count,source.completed_at,source.provider_completion_id) THEN
        RAISE EXCEPTION 'connection test revision source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

CREATE FUNCTION platform_provider_execution.connection_test_binding_guard()
RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
    IF NOT EXISTS (SELECT FROM platform_model_credentials.connection_test t
        WHERE t.id=NEW.id AND NEW.source_id=NEW.id AND t.provider_admission_id=NEW.admission_id) THEN
        RAISE EXCEPTION 'provider connection claim binding mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER connection_test_binding_source BEFORE INSERT ON platform_provider_execution.claim
FOR EACH ROW WHEN (NEW.source='connection_test')
EXECUTE FUNCTION platform_provider_execution.connection_test_binding_guard();

-- Capture every transition, not just the final row in a multi-update transaction.
CREATE FUNCTION platform_model_credentials.provider_test_atomic_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    IF NOT EXISTS (SELECT FROM platform_model_credentials.test_revision r
        WHERE r.test_id=NEW.id AND r.revision=NEW.revision
        AND (r.status,r.evidence_kind,r.code,r.attempt_count,r.completed_at,r.provider_completion_id)
            IS NOT DISTINCT FROM
            (NEW.status,NEW.evidence_kind,NEW.code,NEW.attempt_count,NEW.completed_at,NEW.provider_completion_id))
        OR NOT EXISTS (SELECT FROM platform_model_credentials.outbox e
            WHERE e.source_type='test' AND e.source_id=NEW.id AND e.source_revision=NEW.revision)
        OR NOT EXISTS (SELECT FROM platform_model_credentials.command_receipt c
            WHERE c.test_id=NEW.id AND c.operation='test') THEN
        RAISE EXCEPTION 'provider connection atomic journal incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END; $$;
CREATE CONSTRAINT TRIGGER provider_test_atomic AFTER INSERT OR UPDATE
ON platform_model_credentials.connection_test DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW WHEN (NEW.provider_admission_id IS NOT NULL)
EXECUTE FUNCTION platform_model_credentials.provider_test_atomic_guard();
