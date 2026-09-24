-- Disposable fixture only. Operational rollback retains owner-bound conversation history.
-- Unknown downstream references block this complete transaction; no external schema is altered.
DROP TABLE IF EXISTS platform_conversation.outbox;
ALTER TABLE IF EXISTS platform_conversation.heads DROP CONSTRAINT IF EXISTS conversation_current_revision_fk;
DROP TABLE IF EXISTS platform_conversation.conversation_revisions;
DROP TABLE IF EXISTS platform_conversation.heads;
DROP FUNCTION IF EXISTS platform_conversation.event_guard();
DROP FUNCTION IF EXISTS platform_conversation.revision_guard();
DROP FUNCTION IF EXISTS platform_conversation.head_guard();
DROP FUNCTION IF EXISTS platform_conversation.reject_change();
DROP SCHEMA IF EXISTS platform_conversation;
