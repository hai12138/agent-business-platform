-- Stage D4: task-level browser authorization. The user confirms one task plan per conversation
-- (sites, allowed actions, recipients, contents, attachments); inside it browser_act runs without a
-- per-step confirmation. Executed actions record the grant they ran under.
CREATE TABLE platform_browser.task_grant (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads (id) ON DELETE CASCADE,
    turn_id uuid NOT NULL,
    run_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    goal text NOT NULL CHECK (char_length(goal) BETWEEN 1 AND 300),
    sites jsonb NOT NULL CHECK (jsonb_typeof(sites) = 'array' AND jsonb_array_length(sites) BETWEEN 1 AND 5),
    actions jsonb NOT NULL CHECK (jsonb_typeof(actions) = 'array' AND jsonb_array_length(actions) BETWEEN 1 AND 5
        AND actions <@ '["click","press_enter","submit","select","upload"]'::jsonb),
    recipients jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(recipients) = 'array' AND jsonb_array_length(recipients) <= 20),
    details jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(details) = 'array' AND jsonb_array_length(details) <= 10),
    attachment_ids jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(attachment_ids) = 'array' AND jsonb_array_length(attachment_ids) <= 10),
    state text NOT NULL CHECK (state IN ('proposed', 'active', 'declined', 'superseded', 'ended')),
    end_reason text NULL CHECK (end_reason IS NULL OR char_length(end_reason) <= 120),
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz NULL,
    ended_at timestamptz NULL
);
CREATE UNIQUE INDEX task_grant_proposed_idx ON platform_browser.task_grant (conversation_id) WHERE state = 'proposed';
CREATE UNIQUE INDEX task_grant_active_idx ON platform_browser.task_grant (conversation_id) WHERE state = 'active';
CREATE INDEX task_grant_run_idx ON platform_browser.task_grant (run_id, created_at);

ALTER TABLE platform_browser.pending_action
    ADD COLUMN grant_id uuid NULL REFERENCES platform_browser.task_grant (id) ON DELETE SET NULL;

ALTER TABLE platform_browser.step DROP CONSTRAINT step_tool_name_check;
ALTER TABLE platform_browser.step ADD CONSTRAINT step_tool_name_check CHECK (tool_name IN
    ('browser_open', 'browser_read', 'browser_follow_link', 'browser_scroll', 'browser_type',
     'browser_accounts', 'browser_login', 'browser_act', 'browser_ask_user', 'browser_handoff',
     'browser_plan'));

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
                         'browser_plan'));
