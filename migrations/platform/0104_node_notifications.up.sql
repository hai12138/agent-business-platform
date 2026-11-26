-- Native node-completion notifications (R7): one inbox row per recipient, idempotent per task revision.
CREATE TABLE platform_runtime.node_notifications (
    id uuid PRIMARY KEY,
    task_id uuid NOT NULL REFERENCES platform_runtime.human_tasks(id),
    terminal_revision integer NOT NULL CHECK (terminal_revision >= 1),
    recipient_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id),
    business_name text NOT NULL,
    node_name text NOT NULL,
    message text NOT NULL,
    created_at timestamptz NOT NULL,
    read_at timestamptz NULL,
    UNIQUE (task_id, terminal_revision, recipient_id)
);
CREATE INDEX node_notifications_recipient_idx
    ON platform_runtime.node_notifications (recipient_id, created_at DESC);
CREATE TABLE platform_runtime.node_notification_runs (
    task_id uuid NOT NULL REFERENCES platform_runtime.human_tasks(id),
    terminal_revision integer NOT NULL,
    processed_at timestamptz NOT NULL,
    delivered integer NOT NULL CHECK (delivered >= 0),
    PRIMARY KEY (task_id, terminal_revision)
);
