-- Stage D2: personal site accounts for the agent browser (username and password encrypted with
-- a separate master key, never returned by any API) and the pending browser actions that need the
-- user's confirmation or input. A pending action carries the page fingerprint that is verified
-- again before anything runs; user input for the secure input card is held encrypted until the
-- worker has typed it, then erased.
CREATE TABLE platform_browser.site_credential (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 80),
    site text NOT NULL CHECK (char_length(site) BETWEEN 3 AND 253),
    key_id uuid NOT NULL,
    nonce bytea NOT NULL,
    ciphertext bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz NULL
);
CREATE INDEX site_credential_owner_idx ON platform_browser.site_credential (owner_id)
    WHERE deleted_at IS NULL;

CREATE TABLE platform_browser.pending_action (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads (id) ON DELETE CASCADE,
    turn_id uuid NOT NULL,
    run_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('act', 'ask_user')),
    action text NOT NULL CHECK (char_length(action) <= 500),
    target text NOT NULL CHECK (char_length(target) <= 500),
    prompt text NULL CHECK (prompt IS NULL OR char_length(prompt) <= 500),
    page_url text NULL CHECK (page_url IS NULL OR char_length(page_url) <= 4000),
    form_fields jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(form_fields) = 'array'),
    fingerprint jsonb NOT NULL CHECK (jsonb_typeof(fingerprint) = 'object'),
    spec jsonb NOT NULL CHECK (jsonb_typeof(spec) = 'object'),
    screenshot_id uuid NULL REFERENCES platform_browser.screenshot (id) ON DELETE SET NULL,
    outcome_screenshot_id uuid NULL REFERENCES platform_browser.screenshot (id) ON DELETE SET NULL,
    state text NOT NULL CHECK (state IN
        ('pending', 'confirmed', 'answered', 'cancelled', 'invalidated', 'executed', 'failed')),
    reason text NULL CHECK (reason IS NULL OR char_length(reason) <= 120),
    key_id uuid NULL,
    input_nonce bytea NULL,
    input_ciphertext bytea NULL,
    input_length integer NULL CHECK (input_length IS NULL OR input_length >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz NULL,
    finished_at timestamptz NULL,
    CHECK ((input_ciphertext IS NULL) = (input_nonce IS NULL))
);
CREATE INDEX pending_action_run_idx ON platform_browser.pending_action (run_id, created_at);
CREATE INDEX pending_action_open_idx ON platform_browser.pending_action (state)
    WHERE state IN ('pending', 'confirmed', 'answered');

ALTER TABLE platform_browser.step DROP CONSTRAINT step_tool_name_check;
ALTER TABLE platform_browser.step ADD CONSTRAINT step_tool_name_check CHECK (tool_name IN
    ('browser_open', 'browser_read', 'browser_follow_link', 'browser_scroll', 'browser_type',
     'browser_accounts', 'browser_login', 'browser_act', 'browser_ask_user'));
