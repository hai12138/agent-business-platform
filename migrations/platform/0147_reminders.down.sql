-- Refuses while a reminder-kind notification or a WeChat delivery record exists.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_runtime.node_notifications WHERE kind <> 'node_completed')
       OR EXISTS (SELECT 1 FROM platform_channel_wechat.reminder_deliveries) THEN
        RAISE EXCEPTION 'reminder rows exist';
    END IF;
END $$;
ALTER TABLE platform_channel_wechat.messages DROP COLUMN purpose;
ALTER TABLE platform_channel_wechat.poll_state DROP COLUMN keepalive_context_at;
DROP TABLE platform_channel_wechat.reminder_deliveries;
ALTER TABLE platform_runtime.node_notifications DROP CONSTRAINT node_notifications_kind_task_recipient_key;
ALTER TABLE platform_runtime.node_notifications
    ADD CONSTRAINT node_notifications_task_id_terminal_revision_recipient_id_key
    UNIQUE (task_id, terminal_revision, recipient_id);
ALTER TABLE platform_runtime.node_notifications DROP COLUMN kind;
