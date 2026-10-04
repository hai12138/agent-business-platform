-- Disposable fixture only; operational rollback retains all rows and event history.
DO $$ BEGIN
    IF to_regclass('platform_model_governance.policy') IS NOT NULL THEN
        RAISE EXCEPTION 'rollback 0049 before 0048';
    END IF;
END; $$;
ALTER TABLE IF EXISTS platform_model_governance.registry
    DROP CONSTRAINT IF EXISTS registry_current_revision;
DROP TABLE IF EXISTS platform_model_governance.outbox;
DROP TABLE IF EXISTS platform_model_governance.registry_revision;
DROP TABLE IF EXISTS platform_model_governance.registry;
DROP FUNCTION IF EXISTS platform_model_governance.event_source_guard();
DROP FUNCTION IF EXISTS platform_model_governance.atomic_event_guard();
DROP FUNCTION IF EXISTS platform_model_governance.revision_guard();
DROP FUNCTION IF EXISTS platform_model_governance.draft_guard();
DROP FUNCTION IF EXISTS platform_model_governance.immutable();
DROP SCHEMA IF EXISTS platform_model_governance;
