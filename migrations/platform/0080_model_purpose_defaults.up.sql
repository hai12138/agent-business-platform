-- CR-PLATFORM-SIMPLIFY-001 3b-1: per-purpose default model references.
-- References the model ID only; consumers resolve the current registry revision.
-- purpose_default holds the current entry; purpose_default_revision is the
-- immutable per-aggregate history the shared outbox source guard requires.
CREATE TABLE IF NOT EXISTS platform_model_governance.purpose_default (
    purpose text PRIMARY KEY
        CHECK (purpose IN ('business_analysis','agent_default','knowledge_embedding','knowledge_rerank')),
    aggregate_id uuid NOT NULL,
    registry_id uuid NOT NULL
        REFERENCES platform_model_governance.registry(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision > 0),
    updated_by uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    updated_at timestamptz NOT NULL,
    trace_id uuid NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_model_governance.purpose_default_revision (
    aggregate_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    registry_id uuid
        REFERENCES platform_model_governance.registry(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (aggregate_id,revision)
);
CREATE OR REPLACE FUNCTION platform_model_governance.purpose_default_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE latest bigint;
BEGIN
    SELECT revision INTO latest FROM platform_model_governance.purpose_default_revision
        WHERE aggregate_id=NEW.aggregate_id ORDER BY revision DESC LIMIT 1;
    IF latest IS NULL OR NEW.revision<>latest THEN
        RAISE EXCEPTION 'purpose default revision source required' USING ERRCODE='23514';
    END IF;
    IF TG_OP='UPDATE' AND (NEW.purpose<>OLD.purpose
        OR NEW.aggregate_id<>OLD.aggregate_id OR NEW.revision<>OLD.revision+1) THEN
        RAISE EXCEPTION 'purpose default revision must advance by one' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS purpose_default_guard ON platform_model_governance.purpose_default;
CREATE TRIGGER purpose_default_guard BEFORE INSERT OR UPDATE
    ON platform_model_governance.purpose_default FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.purpose_default_guard();
CREATE OR REPLACE TRIGGER purpose_default_revision_immutable BEFORE UPDATE OR DELETE
    ON platform_model_governance.purpose_default_revision FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
-- Admit purpose-default lifecycle events on the shared governance outbox.
ALTER TABLE platform_model_governance.outbox
    DROP CONSTRAINT outbox_aggregate_type_check,
    DROP CONSTRAINT outbox_operation_check,
    ADD CONSTRAINT outbox_aggregate_type_check
        CHECK (aggregate_type IN ('registry','policy','purpose_default')),
    ADD CONSTRAINT outbox_operation_check
        CHECK (operation IN ('registry.created','registry.revised','registry.disabled',
            'registry.enabled','policy.created','policy.revised',
            'purpose_default.set','purpose_default.cleared'));
