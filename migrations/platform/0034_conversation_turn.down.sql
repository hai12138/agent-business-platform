-- Disposable fixture only. Operational rollback retains messages and all turn revisions.
-- Unknown downstream references block the transaction; existing Conversation/Agent sources remain.
DROP TABLE IF EXISTS platform_conversation.turn_outbox;
ALTER TABLE IF EXISTS platform_conversation.turns DROP CONSTRAINT IF EXISTS turn_current_revision_fk;
ALTER TABLE IF EXISTS platform_conversation.turns DROP CONSTRAINT IF EXISTS turn_message_fk;
DROP TABLE IF EXISTS platform_conversation.turn_revisions;
DROP TABLE IF EXISTS platform_conversation.messages;
DROP TABLE IF EXISTS platform_conversation.turns;
DROP FUNCTION IF EXISTS platform_conversation.turn_event_guard();
DROP FUNCTION IF EXISTS platform_conversation.turn_revision_guard();
DROP FUNCTION IF EXISTS platform_conversation.message_source_guard();
DROP FUNCTION IF EXISTS platform_conversation.turn_source_guard();
