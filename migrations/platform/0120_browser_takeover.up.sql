-- Stage D3: human takeover of an agent browser (slider / puzzle captchas and other steps only a
-- person can do). The browser context lives in the worker, so the owner's input travels through
-- the database: a takeover session, the latest live frame, and an ordered input queue. Typed text
-- is held AES-256-GCM encrypted (the site credential key) until the worker has typed it, then
-- erased; the ledger keeps kinds and lengths only.
CREATE TABLE platform_browser.takeover (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads (id) ON DELETE CASCADE,
    turn_id uuid NOT NULL,
    run_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 300),
    state text NOT NULL CHECK (state IN ('open', 'ended')),
    end_reason text NULL CHECK (end_reason IS NULL OR char_length(end_reason) <= 120),
    input_counts jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(input_counts) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz NULL,
    reported_at timestamptz NULL,
    CHECK ((state = 'ended') = (ended_at IS NOT NULL))
);
CREATE UNIQUE INDEX takeover_open_idx ON platform_browser.takeover (conversation_id) WHERE state = 'open';
CREATE INDEX takeover_run_idx ON platform_browser.takeover (run_id, created_at);

CREATE TABLE platform_browser.takeover_frame (
    takeover_id uuid PRIMARY KEY REFERENCES platform_browser.takeover (id) ON DELETE CASCADE,
    seq bigint NOT NULL,
    media_type text NOT NULL CHECK (media_type IN ('image/jpeg', 'image/png')),
    image bytea NOT NULL CHECK (octet_length(image) BETWEEN 1 AND 4194304),
    width integer NOT NULL CHECK (width BETWEEN 1 AND 4096),
    height integer NOT NULL CHECK (height BETWEEN 1 AND 4096),
    captured_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE platform_browser.takeover_input (
    id bigserial PRIMARY KEY,
    takeover_id uuid NOT NULL REFERENCES platform_browser.takeover (id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('click', 'drag', 'wheel', 'text', 'key')),
    payload jsonb NULL CHECK (payload IS NULL OR pg_column_size(payload) <= 16384),
    key_id uuid NULL,
    text_nonce bytea NULL,
    text_ciphertext bytea NULL,
    text_length integer NULL CHECK (text_length IS NULL OR text_length BETWEEN 1 AND 500),
    created_at timestamptz NOT NULL DEFAULT now(),
    consumed_at timestamptz NULL,
    CHECK ((text_ciphertext IS NULL) = (text_nonce IS NULL))
);
CREATE INDEX takeover_input_open_idx ON platform_browser.takeover_input (takeover_id, id)
    WHERE consumed_at IS NULL;

ALTER TABLE platform_browser.step DROP CONSTRAINT step_tool_name_check;
ALTER TABLE platform_browser.step ADD CONSTRAINT step_tool_name_check CHECK (tool_name IN
    ('browser_open', 'browser_read', 'browser_follow_link', 'browser_scroll', 'browser_type',
     'browser_accounts', 'browser_login', 'browser_act', 'browser_ask_user', 'browser_handoff'));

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
                         'browser_accounts','browser_login','browser_act','browser_ask_user','browser_handoff'));
