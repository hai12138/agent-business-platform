-- Disposable fixture only: retained attachment tool calls block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_conversation.session_attachment_calls) THEN
        RAISE EXCEPTION 'session attachment calls retained';
    END IF;
END $downgrade$;
DROP TABLE IF EXISTS platform_conversation.session_attachment_calls;
DROP FUNCTION IF EXISTS platform_conversation.session_attachment_call_immutable();
