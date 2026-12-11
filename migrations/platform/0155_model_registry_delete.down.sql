DO $migration$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_model_governance.registry WHERE deleted_at IS NOT NULL)
       OR EXISTS (SELECT 1 FROM platform_model_governance.outbox WHERE operation='registry.deleted') THEN
        RAISE EXCEPTION 'deleted models exist';
    END IF;
END
$migration$;
ALTER TABLE platform_model_governance.outbox DROP CONSTRAINT outbox_operation_check;
ALTER TABLE platform_model_governance.outbox ADD CONSTRAINT outbox_operation_check
    CHECK (operation IN ('registry.created','registry.revised','registry.disabled',
        'registry.enabled','policy.created','policy.revised',
        'purpose_default.set','purpose_default.cleared'));
CREATE OR REPLACE FUNCTION platform_model_governance.enable_transition_guard()
RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE
    operation text;
    enabling boolean := false;
    previous record;
    current_revision record;
BEGIN
    IF TG_OP='UPDATE' THEN enabling := OLD.disabled AND NOT NEW.disabled; END IF;
    SELECT o.operation INTO operation FROM platform_model_governance.outbox o
        WHERE o.aggregate_type='registry' AND o.aggregate_id=NEW.id AND o.revision=NEW.revision;
    IF operation IS NULL OR enabling IS DISTINCT FROM (operation='registry.enabled') THEN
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
CREATE OR REPLACE FUNCTION platform_model_governance.registry_enable_draft_guard()
RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 OR NEW.disabled THEN
            RAISE EXCEPTION 'initial draft required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.id<>OLD.id OR NEW.revision<>OLD.revision+1
        OR NEW.environment<>OLD.environment OR NEW.created_by<>OLD.created_by
        OR NEW.created_at<>OLD.created_at
        OR (OLD.disabled AND NOT NEW.disabled AND NEW.environment<>'TEST') THEN
        RAISE EXCEPTION 'invalid metadata transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
ALTER TABLE platform_model_governance.registry
    DROP CONSTRAINT registry_deleted_complete,
    DROP COLUMN deleted_by,
    DROP COLUMN deleted_at;
