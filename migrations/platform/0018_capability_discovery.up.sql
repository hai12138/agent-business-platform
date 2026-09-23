CREATE TABLE IF NOT EXISTS platform_integration.discovery_runs (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    source_id uuid NOT NULL REFERENCES platform_integration.sources(id) ON DELETE RESTRICT,
    digest text NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    UNIQUE(source_id, digest),
    CHECK (payload ?& ARRAY['id','source_id','digest']),
    CHECK ((payload->>'id')::uuid=id AND (payload->>'source_id')::uuid=source_id AND payload->>'digest'=digest)
);
CREATE TABLE IF NOT EXISTS platform_integration.discovery_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY REFERENCES platform_integration.discovery_runs(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE OR REPLACE TRIGGER discovery_guard BEFORE UPDATE OR DELETE ON platform_integration.discovery_runs
FOR EACH ROW EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER discovery_truncate BEFORE TRUNCATE ON platform_integration.discovery_runs
FOR EACH STATEMENT EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER discovery_outbox_guard BEFORE UPDATE OR DELETE ON platform_integration.discovery_outbox
FOR EACH ROW EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER discovery_outbox_truncate BEFORE TRUNCATE ON platform_integration.discovery_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_integration.reject_change();
