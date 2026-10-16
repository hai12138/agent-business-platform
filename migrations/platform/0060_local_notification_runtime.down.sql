-- Disposable empty history only. Operational rollback stops activation/workers and keeps facts.
-- NOWAIT locks precede the guard; no writer can commit between the check and DDL.
LOCK TABLE platform_plugins.runtime_activation, platform_plugins.runtime_occurrence,
    platform_plugins.notification_intent, platform_plugins.runtime_outbox
    IN ACCESS EXCLUSIVE MODE NOWAIT;
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_plugins.runtime_activation)
        OR EXISTS (SELECT FROM platform_plugins.runtime_occurrence)
        OR EXISTS (SELECT FROM platform_plugins.notification_intent)
        OR EXISTS (SELECT FROM platform_plugins.runtime_outbox) THEN
        RAISE EXCEPTION 'notification runtime history must be retained' USING ERRCODE='23514';
    END IF;
END; $$;
DROP TABLE platform_plugins.runtime_outbox RESTRICT;
DROP TABLE platform_plugins.notification_intent RESTRICT;
DROP TABLE platform_plugins.runtime_occurrence RESTRICT;
DROP TABLE platform_plugins.runtime_activation RESTRICT;
DROP FUNCTION platform_plugins.notification_atomic() RESTRICT;
DROP FUNCTION platform_plugins.runtime_outbox_source() RESTRICT;
DROP FUNCTION platform_plugins.notification_intent_source() RESTRICT;
DROP FUNCTION platform_plugins.runtime_occurrence_source() RESTRICT;
DROP FUNCTION platform_plugins.runtime_activation_source() RESTRICT;
