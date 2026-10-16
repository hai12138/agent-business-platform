-- Disposable empty history only. Operational rollback disables workers and keeps facts.
-- NOWAIT locks precede the guard; no writer can commit between the check and DDL.
LOCK TABLE platform_agent.invocations, platform_agent.action_confirmations,
    platform_agent_delivery.intents, platform_agent_delivery.attempts,
    platform_agent_delivery.observations, platform_agent_delivery.outbox
    IN ACCESS EXCLUSIVE MODE NOWAIT;
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_agent_delivery.intents)
        OR EXISTS (SELECT FROM platform_agent_delivery.attempts)
        OR EXISTS (SELECT FROM platform_agent_delivery.observations)
        OR EXISTS (SELECT FROM platform_agent_delivery.outbox)
        OR EXISTS (SELECT FROM platform_agent.invocations WHERE delivery_created_xid IS NOT NULL)
        OR EXISTS (SELECT FROM platform_agent.action_confirmations WHERE delivery_created_xid IS NOT NULL) THEN
        RAISE EXCEPTION 'Agent delivery source and attempt history must be retained' USING ERRCODE='23514';
    END IF;
END; $$;
DROP TABLE platform_agent_delivery.outbox RESTRICT;
DROP TABLE platform_agent_delivery.observations RESTRICT;
DROP TABLE platform_agent_delivery.attempts RESTRICT;
DROP TABLE platform_agent_delivery.intents RESTRICT;
DROP TRIGGER delivery_birth ON platform_agent.invocations;
DROP TRIGGER delivery_birth ON platform_agent.action_confirmations;
ALTER TABLE platform_agent.invocations DROP COLUMN delivery_created_xid RESTRICT;
ALTER TABLE platform_agent.action_confirmations DROP COLUMN delivery_created_xid RESTRICT;
DROP FUNCTION platform_agent_delivery.stamp_source() RESTRICT;
DROP FUNCTION platform_agent_delivery.intent_source_guard() RESTRICT;
DROP FUNCTION platform_agent_delivery.attempt_guard() RESTRICT;
DROP FUNCTION platform_agent_delivery.observation_guard() RESTRICT;
DROP FUNCTION platform_agent_delivery.outbox_guard() RESTRICT;
DROP FUNCTION platform_agent_delivery.atomic_guard() RESTRICT;
DROP FUNCTION platform_agent_delivery.reject_change() RESTRICT;
DROP SCHEMA platform_agent_delivery RESTRICT;
