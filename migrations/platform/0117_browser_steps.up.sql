-- Stage D1: audit ledger of agent browser steps and their screenshots. Typed text is never
-- stored (the action summary keeps its length only). Rows follow the conversation: removing a
-- conversation removes its steps and screenshots.
CREATE SCHEMA platform_browser;

CREATE TABLE platform_browser.screenshot (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads (id) ON DELETE CASCADE,
    owner_id uuid NOT NULL,
    png bytea NOT NULL,
    byte_length integer NOT NULL CHECK (byte_length BETWEEN 1 AND 8388608),
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (octet_length(png) = byte_length)
);

CREATE TABLE platform_browser.step (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads (id) ON DELETE CASCADE,
    turn_id uuid NOT NULL,
    run_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    tool_name text NOT NULL CHECK (tool_name IN
        ('browser_open', 'browser_read', 'browser_follow_link', 'browser_scroll', 'browser_type')),
    url text NULL CHECK (url IS NULL OR char_length(url) <= 4000),
    page_title text NULL CHECK (page_title IS NULL OR char_length(page_title) <= 500),
    action text NOT NULL CHECK (char_length(action) <= 500),
    screenshot_id uuid NULL REFERENCES platform_browser.screenshot (id) ON DELETE SET NULL,
    outcome text NOT NULL CHECK (outcome IN ('ok', 'error')),
    error_code text NULL CHECK (error_code IS NULL OR char_length(error_code) <= 120),
    duration_ms integer NOT NULL CHECK (duration_ms >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX step_conversation_idx ON platform_browser.step (conversation_id, created_at);
CREATE INDEX step_run_idx ON platform_browser.step (run_id, created_at);
