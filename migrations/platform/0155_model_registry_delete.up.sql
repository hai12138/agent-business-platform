-- CR-MODEL-SIMPLIFY-PATCH B: a model can be deleted (credential destroyed, history kept). The registry row stays
-- as a disabled, deleted tombstone so ledgers, conversations and audit still resolve its name.
ALTER TABLE platform_model_governance.registry
    ADD COLUMN deleted_at timestamptz,
    ADD COLUMN deleted_by uuid REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    ADD CONSTRAINT registry_deleted_complete
        CHECK (((deleted_at IS NULL) = (deleted_by IS NULL)) AND (deleted_at IS NULL OR disabled));
CREATE OR REPLACE FUNCTION platform_model_governance.registry_enable_draft_guard()
RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 OR NEW.disabled OR NEW.deleted_at IS NOT NULL THEN
            RAISE EXCEPTION 'initial draft required' USING ERRCODE='23514';
        END IF;
    ELSIF OLD.deleted_at IS NOT NULL THEN
        RAISE EXCEPTION 'invalid metadata transition' USING ERRCODE='23514';
    ELSIF NEW.id<>OLD.id OR NEW.revision<>OLD.revision+1
        OR NEW.environment<>OLD.environment OR NEW.created_by<>OLD.created_by
        OR NEW.created_at<>OLD.created_at
        OR (OLD.disabled AND NOT NEW.disabled AND NEW.environment<>'TEST') THEN
        RAISE EXCEPTION 'invalid metadata transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.enable_transition_guard()
RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE
    operation text;
    enabling boolean := false;
    deleting boolean := false;
    previous record;
    current_revision record;
BEGIN
    IF TG_OP='UPDATE' THEN
        enabling := OLD.disabled AND NOT NEW.disabled;
        deleting := OLD.deleted_at IS NULL AND NEW.deleted_at IS NOT NULL;
    END IF;
    SELECT o.operation INTO operation FROM platform_model_governance.outbox o
        WHERE o.aggregate_type='registry' AND o.aggregate_id=NEW.id AND o.revision=NEW.revision;
    IF operation IS NULL OR enabling IS DISTINCT FROM (operation='registry.enabled')
        OR deleting IS DISTINCT FROM (operation='registry.deleted') THEN
        RAISE EXCEPTION 'enable event transition mismatch' USING ERRCODE='23514';
    END IF;
    IF enabling THEN
        SELECT * INTO previous FROM platform_model_governance.registry_revision
            WHERE aggregate_id=NEW.id AND revision=OLD.revision;
        SELECT * INTO current_revision FROM platform_model_governance.registry_revision
            WHERE aggregate_id=NEW.id AND revision=NEW.revision;
        IF NEW.environment<>'TEST' OR previous.aggregate_id IS NULL
            OR current_revision.aggregate_id IS NULL
            OR current_revision.configuration IS DISTINCT FROM previous.configuration
            OR current_revision.digest IS DISTINCT FROM previous.digest THEN
            RAISE EXCEPTION 'enable must retain exact TEST configuration' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NULL;
END; $$;
ALTER TABLE platform_model_governance.outbox DROP CONSTRAINT outbox_operation_check;
ALTER TABLE platform_model_governance.outbox ADD CONSTRAINT outbox_operation_check
    CHECK (operation IN ('registry.created','registry.revised','registry.disabled',
        'registry.enabled','registry.deleted','policy.created','policy.revised',
        'purpose_default.set','purpose_default.cleared'));
