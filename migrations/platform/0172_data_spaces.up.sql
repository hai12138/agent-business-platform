-- CR-DATA-SPACES-20261221: data spaces (资料库) with platform-held tables, their field revisions,
-- records and record history, the conversation proposals that change them, the four conversation
-- tool names and the WeChat confirmation of a proposal.
CREATE SCHEMA platform_data_space;

CREATE TABLE platform_data_space.spaces (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES platform_organization.organizations (id),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
    description text NOT NULL DEFAULT '' CHECK (char_length(description) <= 2000),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz NULL
);
CREATE INDEX spaces_tenant_idx ON platform_data_space.spaces (tenant_id);

CREATE TABLE platform_data_space.tables (
    id uuid PRIMARY KEY,
    space_id uuid NOT NULL REFERENCES platform_data_space.spaces (id),
    tenant_id uuid NOT NULL REFERENCES platform_organization.organizations (id),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
    description text NOT NULL DEFAULT '' CHECK (char_length(description) <= 2000),
    definition jsonb NOT NULL CHECK (jsonb_typeof(definition) = 'object'),
    revision integer NOT NULL CHECK (revision >= 1),
    created_via text NOT NULL CHECK (created_via IN ('console', 'conversation', 'import')),
    link jsonb NULL CHECK (link IS NULL OR jsonb_typeof(link) = 'object'),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz NULL
);
CREATE UNIQUE INDEX tables_name_idx ON platform_data_space.tables (space_id, name) WHERE archived_at IS NULL;

CREATE TABLE platform_data_space.table_revisions (
    table_id uuid NOT NULL REFERENCES platform_data_space.tables (id),
    revision integer NOT NULL CHECK (revision >= 1),
    definition jsonb NOT NULL CHECK (jsonb_typeof(definition) = 'object'),
    changed_by uuid NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(),
    proposal_id uuid NULL,
    PRIMARY KEY (table_id, revision)
);

CREATE TABLE platform_data_space.rows (
    id uuid PRIMARY KEY,
    table_id uuid NOT NULL REFERENCES platform_data_space.tables (id),
    data jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'),
    identity text NULL CHECK (identity IS NULL OR char_length(identity) <= 1000),
    version integer NOT NULL CHECK (version >= 1),
    state text NOT NULL CHECK (state IN ('active', 'inactive')),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX rows_table_idx ON platform_data_space.rows (table_id, created_at, id);
CREATE INDEX rows_data_idx ON platform_data_space.rows USING gin (data jsonb_path_ops);
CREATE UNIQUE INDEX rows_identity_idx ON platform_data_space.rows (table_id, identity)
    WHERE identity IS NOT NULL AND state = 'active';

CREATE TABLE platform_data_space.row_history (
    row_id uuid NOT NULL REFERENCES platform_data_space.rows (id),
    version integer NOT NULL CHECK (version >= 1),
    table_id uuid NOT NULL REFERENCES platform_data_space.tables (id),
    data jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'),
    state text NOT NULL CHECK (state IN ('active', 'inactive')),
    changed_by uuid NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(),
    via text NOT NULL CHECK (via IN ('console', 'conversation', 'import', 'external')),
    proposal_id uuid NULL,
    PRIMARY KEY (row_id, version)
);
CREATE INDEX row_history_table_idx ON platform_data_space.row_history (table_id, changed_at DESC);

CREATE FUNCTION platform_data_space.reject_history_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'data space history is append-only' USING ERRCODE = 'check_violation';
END $$;
CREATE TRIGGER row_history_append_only BEFORE UPDATE OR DELETE ON platform_data_space.row_history
    FOR EACH ROW EXECUTE FUNCTION platform_data_space.reject_history_change();
CREATE TRIGGER table_revisions_append_only BEFORE UPDATE OR DELETE ON platform_data_space.table_revisions
    FOR EACH ROW EXECUTE FUNCTION platform_data_space.reject_history_change();

CREATE TABLE platform_data_space.proposals (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES platform_organization.organizations (id),
    space_id uuid NOT NULL REFERENCES platform_data_space.spaces (id),
    table_id uuid NULL REFERENCES platform_data_space.tables (id),
    kind text NOT NULL CHECK (kind IN ('create_table', 'add_fields', 'rows')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    state text NOT NULL CHECK (state IN ('proposed', 'confirmed', 'declined', 'failed', 'unknown')),
    owner_id uuid NOT NULL,
    agent_id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    turn_id uuid NOT NULL,
    run_id uuid NOT NULL,
    result jsonb NULL CHECK (result IS NULL OR jsonb_typeof(result) = 'object'),
    error_code text NULL CHECK (error_code IS NULL OR char_length(error_code) <= 120),
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz NULL,
    CHECK ((state = 'proposed') = (decided_at IS NULL))
);
CREATE INDEX proposals_run_idx ON platform_data_space.proposals (run_id, created_at);
CREATE INDEX proposals_owner_idx ON platform_data_space.proposals (owner_id, state);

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
                         'data_table_propose_table')
           OR tool_name ~ '^query_data_[0-9a-f]{8}$');

ALTER TABLE platform_channel_wechat.conversations
    ADD COLUMN pending_data_proposal_id uuid NULL
        REFERENCES platform_data_space.proposals (id) ON DELETE SET NULL;
