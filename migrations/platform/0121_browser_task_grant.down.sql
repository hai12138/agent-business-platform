-- Disposable fixture only: retained task grants and plan calls block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_browser.task_grant)
       OR EXISTS (SELECT 1 FROM platform_browser.step WHERE tool_name = 'browser_plan')
       OR EXISTS (SELECT 1 FROM platform_conversation.session_attachment_calls
                  WHERE tool_name = 'browser_plan') THEN
        RAISE EXCEPTION 'browser task grants retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_conversation.session_attachment_calls DROP CONSTRAINT IF EXISTS session_attachment_calls_tool_name_check;
ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT session_attachment_calls_tool_name_check
    CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge',
                         'query_process_metrics','show_chart',
                         'browser_open','browser_read','browser_follow_link','browser_scroll','browser_type',
                         'browser_accounts','browser_login','browser_act','browser_ask_user','browser_handoff'));
ALTER TABLE platform_browser.step DROP CONSTRAINT step_tool_name_check;
ALTER TABLE platform_browser.step ADD CONSTRAINT step_tool_name_check CHECK (tool_name IN
    ('browser_open', 'browser_read', 'browser_follow_link', 'browser_scroll', 'browser_type',
     'browser_accounts', 'browser_login', 'browser_act', 'browser_ask_user', 'browser_handoff'));
ALTER TABLE platform_browser.pending_action DROP COLUMN grant_id;
DROP TABLE platform_browser.task_grant;
