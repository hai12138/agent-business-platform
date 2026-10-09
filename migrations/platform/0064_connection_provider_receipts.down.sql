-- Operational down cannot erase even a pending Provider test admission.
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_model_credentials.connection_test WHERE provider_admission_id IS NOT NULL OR provider_completion_id IS NOT NULL)
        OR EXISTS (SELECT FROM platform_model_credentials.test_revision WHERE provider_completion_id IS NOT NULL) THEN
        RAISE EXCEPTION 'retained provider connection history prevents downgrade' USING ERRCODE='23514';
    END IF;
END; $$;
DROP TRIGGER provider_test_atomic ON platform_model_credentials.connection_test;
DROP FUNCTION platform_model_credentials.provider_test_atomic_guard() RESTRICT;
DROP TRIGGER connection_test_binding_source ON platform_provider_execution.claim;
DROP FUNCTION platform_provider_execution.connection_test_binding_guard() RESTRICT;
ALTER TABLE platform_model_credentials.connection_test
    DROP CONSTRAINT connection_test_evidence_kind_check,
    DROP CONSTRAINT connection_test_check1;
ALTER TABLE platform_model_credentials.connection_test
    ADD CONSTRAINT connection_test_evidence_kind_check CHECK (evidence_kind IS NULL OR evidence_kind IN ('synthetic_transport')),
    ADD CONSTRAINT connection_test_check1 CHECK ((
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
    ) IS TRUE);
ALTER TABLE platform_model_credentials.connection_test DROP CONSTRAINT provider_completion_shape;
ALTER TABLE platform_model_credentials.test_revision
    DROP CONSTRAINT test_revision_evidence_kind_check,
    DROP CONSTRAINT test_revision_check;
ALTER TABLE platform_model_credentials.test_revision
    ADD CONSTRAINT test_revision_evidence_kind_check CHECK (evidence_kind IS NULL OR evidence_kind IN ('synthetic_transport')),
    ADD CONSTRAINT test_revision_check CHECK ((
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
    ) IS TRUE);
ALTER TABLE platform_model_credentials.test_revision DROP CONSTRAINT provider_completion_shape;
CREATE OR REPLACE FUNCTION platform_model_credentials.test_guard() RETURNS trigger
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

CREATE OR REPLACE FUNCTION platform_model_credentials.test_revision_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; BEGIN
    SELECT * INTO source FROM platform_model_credentials.connection_test WHERE id=NEW.test_id;
    IF (NEW.revision,NEW.status,NEW.evidence_kind,NEW.code,NEW.attempt_count,NEW.completed_at)
        IS DISTINCT FROM (source.revision,source.status,source.evidence_kind,source.code,
            source.attempt_count,source.completed_at) THEN
        RAISE EXCEPTION 'connection test revision source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

ALTER TABLE platform_model_credentials.test_revision DROP COLUMN provider_completion_id RESTRICT;
ALTER TABLE platform_model_credentials.connection_test DROP COLUMN provider_completion_id RESTRICT,
    DROP COLUMN provider_admission_id RESTRICT;
