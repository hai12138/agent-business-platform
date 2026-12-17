-- Disposable fixture only: retained scheduled tasks, their inbox rows or tool calls block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.scheduled_tasks)
       OR EXISTS (SELECT 1 FROM platform_runtime.node_notifications WHERE kind = 'scheduled_task')
       OR EXISTS (SELECT 1 FROM platform_conversation.session_attachment_calls
                  WHERE tool_name LIKE 'schedule_task_%') THEN
        RAISE EXCEPTION 'scheduled tasks retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_channel_wechat.conversations DROP COLUMN pending_schedule_id;
ALTER TABLE platform_runtime.node_notifications DROP CONSTRAINT node_notifications_source_check;
ALTER TABLE platform_runtime.node_notifications DROP CONSTRAINT node_notifications_kind_check;
ALTER TABLE platform_runtime.node_notifications ADD CONSTRAINT node_notifications_kind_check
    CHECK (kind IN ('node_completed', 'task_assigned', 'task_due_soon', 'task_overdue'));
ALTER TABLE platform_runtime.node_notifications
    DROP COLUMN scheduled_run_id, DROP COLUMN agent_id, DROP COLUMN conversation_id;
ALTER TABLE platform_runtime.node_notifications ALTER COLUMN instance_id SET NOT NULL;
ALTER TABLE platform_runtime.node_notifications ALTER COLUMN task_id SET NOT NULL;
ALTER TABLE platform_conversation.session_attachment_calls DROP CONSTRAINT session_attachment_calls_tool_name_check;
ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT session_attachment_calls_tool_name_check
    CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge',
                         'query_process_metrics','show_chart',
                         'browser_open','browser_read','browser_follow_link','browser_scroll','browser_type',
                         'browser_accounts','browser_login','browser_act','browser_ask_user','browser_handoff',
                         'browser_plan')
           OR tool_name ~ '^query_data_[0-9a-f]{8}$');
DROP TABLE platform_agent.scheduled_task_runs;
DROP TABLE platform_agent.scheduled_tasks;
