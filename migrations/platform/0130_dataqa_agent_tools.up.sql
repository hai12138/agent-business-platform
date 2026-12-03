-- Stage E3c: agents assemble 问数 models. Each assembled model is one fixed tool
-- `query_data_<8 hex of the model id>`; its calls are retained with the other fixed tool calls,
-- and the 问数 query ledger records the conversation of an agent query.
DO $up$
DECLARE c record;
BEGIN
    FOR c IN SELECT conname FROM pg_constraint
             WHERE conrelid = 'platform_conversation.session_attachment_calls'::regclass AND contype = 'c'
               AND pg_get_constraintdef(oid) LIKE '%tool_name%'
    LOOP
        EXECUTE format('ALTER TABLE platform_conversation.session_attachment_calls DROP CONSTRAINT %I', c.conname);
    END LOOP;
END $up$;
ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT session_attachment_calls_tool_name_check
    CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge',
                         'query_process_metrics','show_chart',
                         'browser_open','browser_read','browser_follow_link','browser_scroll','browser_type',
                         'browser_accounts','browser_login','browser_act','browser_ask_user','browser_handoff',
                         'browser_plan')
           OR tool_name ~ '^query_data_[0-9a-f]{8}$');
ALTER TABLE platform_dataqa.query_ledger ADD COLUMN conversation_id uuid NULL;
