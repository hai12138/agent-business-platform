-- Disposable fixture only: retained browser tool calls block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_conversation.session_attachment_calls
               WHERE tool_name LIKE 'browser\_%') THEN
        RAISE EXCEPTION 'browser session calls retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_conversation.session_attachment_calls DROP CONSTRAINT IF EXISTS session_attachment_calls_tool_name_check;
ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT session_attachment_calls_tool_name_check
    CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge',
                         'query_process_metrics','show_chart'));
