-- Disposable fixture only: retained data spaces, proposals or data-table tool calls block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_data_space.spaces)
       OR EXISTS (SELECT 1 FROM platform_data_space.proposals)
       OR EXISTS (SELECT 1 FROM platform_conversation.session_attachment_calls
                  WHERE tool_name LIKE 'data_table_%') THEN
        RAISE EXCEPTION 'data spaces retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_channel_wechat.conversations DROP COLUMN pending_data_proposal_id;
ALTER TABLE platform_conversation.session_attachment_calls DROP CONSTRAINT session_attachment_calls_tool_name_check;
ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT session_attachment_calls_tool_name_check
    CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge',
                         'query_process_metrics','show_chart',
                         'browser_open','browser_read','browser_follow_link','browser_scroll','browser_type',
                         'browser_accounts','browser_login','browser_act','browser_ask_user','browser_handoff',
                         'browser_plan',
                         'schedule_task_propose','schedule_task_list','schedule_task_pause',
                         'schedule_task_resume','schedule_task_delete')
           OR tool_name ~ '^query_data_[0-9a-f]{8}$');
DROP SCHEMA platform_data_space CASCADE;
