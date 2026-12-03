-- Disposable fixture only. Operational rollback retains the agent 问数 tool calls.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_conversation.session_attachment_calls WHERE tool_name ~ '^query_data_[0-9a-f]{8}$')
       OR EXISTS (SELECT 1 FROM platform_dataqa.query_ledger WHERE conversation_id IS NOT NULL) THEN
        RAISE EXCEPTION 'agent 问数 tool calls retained';
    END IF;
END $downgrade$;
DO $down$
DECLARE c record;
BEGIN
    FOR c IN SELECT conname FROM pg_constraint
             WHERE conrelid = 'platform_conversation.session_attachment_calls'::regclass AND contype = 'c'
               AND pg_get_constraintdef(oid) LIKE '%tool_name%'
    LOOP
        EXECUTE format('ALTER TABLE platform_conversation.session_attachment_calls DROP CONSTRAINT %I', c.conname);
    END LOOP;
END $down$;
ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT session_attachment_calls_tool_name_check
    CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge',
                         'query_process_metrics','show_chart',
                         'browser_open','browser_read','browser_follow_link','browser_scroll','browser_type',
                         'browser_accounts','browser_login','browser_act','browser_ask_user','browser_handoff',
                         'browser_plan'));
ALTER TABLE platform_dataqa.query_ledger DROP COLUMN conversation_id;
