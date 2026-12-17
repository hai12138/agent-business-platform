-- CR-AGENT-SCHEDULED-TASKS-20261217: user-confirmed scheduled agent requests, their runs, the
-- conversation tool names, the inbox row of a run and the WeChat confirmation of a proposal.
CREATE TABLE platform_agent.scheduled_tasks (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    configuration_id uuid NOT NULL,
    channel text NOT NULL CHECK (channel IN ('web', 'h5', 'wechat')),
    mode text NOT NULL CHECK (mode IN ('candidate_test', 'runtime')),
    source_conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    source_turn_id uuid NOT NULL,
    source_run_id uuid NOT NULL,
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 60),
    instruction text NOT NULL CHECK (char_length(instruction) BETWEEN 1 AND 2000),
    recurrence jsonb NOT NULL CHECK (jsonb_typeof(recurrence) = 'object'
        AND recurrence->>'kind' IN ('once', 'daily', 'workdays', 'weekly', 'monthly', 'interval')),
    end_date date NULL,
    replaces_id uuid NULL REFERENCES platform_agent.scheduled_tasks(id) ON DELETE RESTRICT,
    state text NOT NULL CHECK (state IN
        ('proposed', 'declined', 'superseded', 'active', 'paused', 'deleted', 'ended', 'replaced')),
    end_reason text NULL CHECK (end_reason IS NULL OR char_length(end_reason) <= 120),
    anchor_at timestamptz NULL,
    next_run_at timestamptz NULL,
    consecutive_failures integer NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (state <> 'active' OR next_run_at IS NOT NULL)
);
CREATE INDEX scheduled_tasks_due_idx ON platform_agent.scheduled_tasks (next_run_at) WHERE state = 'active';
CREATE INDEX scheduled_tasks_owner_idx ON platform_agent.scheduled_tasks (owner_id, agent_id, state);
CREATE INDEX scheduled_tasks_run_idx ON platform_agent.scheduled_tasks (source_run_id, created_at);
CREATE UNIQUE INDEX scheduled_tasks_proposed_idx ON platform_agent.scheduled_tasks (source_conversation_id)
    WHERE state = 'proposed';

CREATE TABLE platform_agent.scheduled_task_runs (
    id uuid PRIMARY KEY,
    task_id uuid NOT NULL REFERENCES platform_agent.scheduled_tasks(id) ON DELETE RESTRICT,
    due_at timestamptz NOT NULL,
    conversation_id uuid NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NULL,
    status text NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    error_code text NULL CHECK (error_code IS NULL OR char_length(error_code) <= 120),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz NULL,
    UNIQUE (task_id, due_at),
    CHECK ((status = 'running') = (finished_at IS NULL))
);
CREATE INDEX scheduled_task_runs_running_idx ON platform_agent.scheduled_task_runs (started_at) WHERE status = 'running';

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
                         'schedule_task_resume','schedule_task_delete')
           OR tool_name ~ '^query_data_[0-9a-f]{8}$');

ALTER TABLE platform_runtime.node_notifications ALTER COLUMN task_id DROP NOT NULL;
ALTER TABLE platform_runtime.node_notifications ALTER COLUMN instance_id DROP NOT NULL;
ALTER TABLE platform_runtime.node_notifications
    ADD COLUMN conversation_id uuid NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    ADD COLUMN agent_id uuid NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    ADD COLUMN scheduled_run_id uuid NULL UNIQUE
        REFERENCES platform_agent.scheduled_task_runs(id) ON DELETE RESTRICT;
ALTER TABLE platform_runtime.node_notifications DROP CONSTRAINT node_notifications_kind_check;
ALTER TABLE platform_runtime.node_notifications ADD CONSTRAINT node_notifications_kind_check
    CHECK (kind IN ('node_completed', 'task_assigned', 'task_due_soon', 'task_overdue', 'scheduled_task'));
ALTER TABLE platform_runtime.node_notifications ADD CONSTRAINT node_notifications_source_check
    CHECK (CASE WHEN kind = 'scheduled_task'
                THEN task_id IS NULL AND instance_id IS NULL AND scheduled_run_id IS NOT NULL
                     AND agent_id IS NOT NULL
                ELSE task_id IS NOT NULL AND instance_id IS NOT NULL AND scheduled_run_id IS NULL END);

ALTER TABLE platform_channel_wechat.conversations
    ADD COLUMN pending_schedule_id uuid NULL REFERENCES platform_agent.scheduled_tasks(id) ON DELETE SET NULL;
