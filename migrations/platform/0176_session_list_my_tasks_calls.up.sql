-- CR-AGENT-MY-TASKS-20261223: the fixed tool `list_my_tasks` records its calls with the other
-- fixed tool calls. Every name accepted before stays accepted.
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
                         'browser_plan',
                         'schedule_task_propose','schedule_task_list','schedule_task_pause',
                         'schedule_task_resume','schedule_task_delete',
                         'data_table_list','data_table_query','data_table_propose_rows',
                         'data_table_propose_table','list_my_tasks')
           OR tool_name ~ '^query_data_[0-9a-f]{8}$');
