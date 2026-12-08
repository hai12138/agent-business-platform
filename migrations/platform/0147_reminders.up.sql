-- CR-CHANNEL-CLAWBOT step 3: reminder kinds in the inbox (new todo, due soon, overdue) and the
-- WeChat delivery record of every inbox row. Existing rows stay `node_completed`.
ALTER TABLE platform_runtime.node_notifications
    ADD COLUMN kind text NOT NULL DEFAULT 'node_completed'
    CONSTRAINT node_notifications_kind_check
    CHECK (kind IN ('node_completed', 'task_assigned', 'task_due_soon', 'task_overdue'));
ALTER TABLE platform_runtime.node_notifications
    DROP CONSTRAINT node_notifications_task_id_terminal_revision_recipient_id_key;
-- reminder kinds use terminal_revision = 1: one row per (kind, task, recipient)
ALTER TABLE platform_runtime.node_notifications
    ADD CONSTRAINT node_notifications_kind_task_recipient_key
    UNIQUE (kind, task_id, terminal_revision, recipient_id);

-- ## wechat
CREATE TABLE platform_channel_wechat.reminder_deliveries (
    notification_id uuid NOT NULL REFERENCES platform_runtime.node_notifications(id) ON DELETE RESTRICT,
    binding_id uuid NOT NULL REFERENCES platform_channel_wechat.bindings(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('sent', 'pending', 'retry', 'failed')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error_code text NULL,
    sent_tokenless boolean NOT NULL DEFAULT false,
    next_attempt_at timestamptz NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz NULL,
    PRIMARY KEY (notification_id, binding_id)
);
CREATE INDEX reminder_delivery_binding_status ON platform_channel_wechat.reminder_deliveries (binding_id, status);
ALTER TABLE platform_channel_wechat.poll_state ADD COLUMN keepalive_context_at timestamptz NULL;
ALTER TABLE platform_channel_wechat.messages ADD COLUMN purpose text NULL;
