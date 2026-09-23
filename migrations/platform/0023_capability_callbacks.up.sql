CREATE SCHEMA IF NOT EXISTS platform_capability_callback;
CREATE TABLE IF NOT EXISTS platform_capability_callback.receipts (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    invocation_id uuid NOT NULL,
    known_invocation_id uuid REFERENCES platform_capability_runtime.invocations(id) ON DELETE RESTRICT,
    source_id uuid,
    event_id uuid,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    UNIQUE (source_id,event_id),
    CHECK ((source_id IS NULL) = (event_id IS NULL)),
    CHECK (known_invocation_id IS NULL OR known_invocation_id=invocation_id),
    CHECK (payload ?& ARRAY['id','invocation_id','known_invocation_id','source_id','event_id','state','fingerprint','actor']),
    CHECK ((payload->>'id')::uuid=id AND (payload->>'invocation_id')::uuid=invocation_id),
    CHECK ((payload->>'source_id')::uuid IS NOT DISTINCT FROM source_id
        AND (payload->>'event_id')::uuid IS NOT DISTINCT FROM event_id
        AND (payload->>'known_invocation_id')::uuid IS NOT DISTINCT FROM known_invocation_id),
    CHECK (payload->>'state' IN ('accepted','quarantined')),
    CHECK (payload->>'state'<>'accepted' OR (known_invocation_id IS NOT NULL AND event_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS platform_capability_callback.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    receipt_id uuid NOT NULL UNIQUE REFERENCES platform_capability_callback.receipts(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL
);
CREATE OR REPLACE FUNCTION platform_capability_callback.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'callback evidence is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE TRIGGER receipt_guard BEFORE UPDATE OR DELETE ON platform_capability_callback.receipts
FOR EACH ROW EXECUTE FUNCTION platform_capability_callback.reject_change();
CREATE OR REPLACE TRIGGER receipt_truncate BEFORE TRUNCATE ON platform_capability_callback.receipts
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_callback.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_capability_callback.outbox
FOR EACH ROW EXECUTE FUNCTION platform_capability_callback.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_capability_callback.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_callback.reject_change();
