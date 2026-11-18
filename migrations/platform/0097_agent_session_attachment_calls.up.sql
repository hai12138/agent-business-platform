-- 6A-5 phase B: calls of the two fixed attachment tools and their results, retained per run.
CREATE TABLE IF NOT EXISTS platform_conversation.session_attachment_calls (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL,
    turn_id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    tool_name text NOT NULL CHECK (tool_name IN ('list_attachments','read_attachment')),
    input jsonb NOT NULL CHECK (pg_column_size(input) <= 4096),
    status text NOT NULL CHECK (status IN ('ok','error')),
    result jsonb CHECK (result IS NULL OR pg_column_size(result) <= 65536),
    error_code text CHECK (error_code IS NULL OR char_length(error_code) BETWEEN 1 AND 120),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    CHECK ((status = 'ok') = (error_code IS NULL)),
    FOREIGN KEY (run_id, turn_id, conversation_id, owner_id)
        REFERENCES platform_conversation.session_runs (id, turn_id, conversation_id, owner_id)
        ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS session_attachment_calls_run ON platform_conversation.session_attachment_calls (run_id, created_at);
CREATE OR REPLACE FUNCTION platform_conversation.session_attachment_call_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'session attachment calls are immutable' USING ERRCODE = '23514';
END $$;
CREATE OR REPLACE TRIGGER session_attachment_call_immutable
    BEFORE UPDATE OR DELETE ON platform_conversation.session_attachment_calls
    FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_attachment_call_immutable();
