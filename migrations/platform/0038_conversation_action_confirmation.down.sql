-- Disposable fixture only. Operational rollback pauses admission and retains Human causes.
-- A later Runtime execution association must block this rollback through restrictive references.
DROP TABLE IF EXISTS platform_agent.action_confirmation_outbox RESTRICT;
DROP TABLE IF EXISTS platform_agent.action_confirmations RESTRICT;
DROP TABLE IF EXISTS platform_agent.action_offers RESTRICT;
DROP FUNCTION IF EXISTS platform_agent.action_confirmation_event_guard() RESTRICT;
DROP FUNCTION IF EXISTS platform_agent.action_confirmation_source_guard() RESTRICT;
DROP FUNCTION IF EXISTS platform_agent.action_offer_source_guard() RESTRICT;
