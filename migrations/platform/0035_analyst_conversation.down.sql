-- Disposable fixture only. Operational rollback retains conversations, proposals and Business facts.
-- No CASCADE: unexpected downstream references refuse rollback atomically.
DROP TABLE IF EXISTS platform_business.analyst_outbox;
DROP TABLE IF EXISTS platform_business.analyst_confirmations;
ALTER TABLE IF EXISTS platform_business.analyst_turns DROP CONSTRAINT IF EXISTS analyst_user_message_fk;
DROP TABLE IF EXISTS platform_business.analyst_messages;
ALTER TABLE IF EXISTS platform_business.analyst_turns DROP CONSTRAINT IF EXISTS analyst_current_revision_fk;
DROP TABLE IF EXISTS platform_business.analyst_turn_revisions;
DROP TABLE IF EXISTS platform_business.analyst_turns;
DROP TABLE IF EXISTS platform_business.analyst_conversations;
DROP FUNCTION IF EXISTS platform_business.analyst_message_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_confirmation_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_conversation_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_outbox_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_revision_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_turn_guard();
