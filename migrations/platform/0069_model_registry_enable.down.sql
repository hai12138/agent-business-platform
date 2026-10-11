-- Disposable fixtures only, in one transaction. Never erase retained enable history.
LOCK TABLE platform_model_governance.registry, platform_model_governance.outbox
    IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_model_governance.outbox WHERE operation='registry.enabled') THEN
        RAISE EXCEPTION 'retained enable history prevents down' USING ERRCODE='23514';
    END IF;
END; $$;
CREATE OR REPLACE TRIGGER registry_draft BEFORE INSERT OR UPDATE
    ON platform_model_governance.registry FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.draft_guard();
DROP TRIGGER registry_enable_transition ON platform_model_governance.registry;
DROP FUNCTION platform_model_governance.enable_transition_guard() RESTRICT;
DROP FUNCTION platform_model_governance.registry_enable_draft_guard() RESTRICT;
ALTER TABLE platform_model_governance.outbox DROP CONSTRAINT outbox_operation_check;
ALTER TABLE platform_model_governance.outbox ADD CONSTRAINT outbox_operation_check
    CHECK (operation IN ('registry.created','registry.revised','registry.disabled',
        'policy.created','policy.revised'));
