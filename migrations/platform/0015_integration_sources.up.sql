CREATE SCHEMA IF NOT EXISTS platform_integration;
CREATE TABLE IF NOT EXISTS platform_integration.sources (
    id uuid PRIMARY KEY,
    revision integer NOT NULL CHECK (revision > 0),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    CHECK (payload ?& ARRAY['id', 'revision', 'kind', 'enabled']),
    CHECK ((payload->>'id')::uuid = id AND (payload->>'revision')::integer = revision),
    CHECK (payload->>'kind' IN ('rest', 'postgresql', 'event'))
);
CREATE TABLE IF NOT EXISTS platform_integration.bindings (
    id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    source_id uuid NOT NULL REFERENCES platform_integration.sources(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment IN ('TEST', 'PROD')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    PRIMARY KEY (id, revision),
    CHECK (payload ?& ARRAY['id', 'revision', 'source_id', 'environment', 'enabled']),
    CHECK ((payload->>'id')::uuid = id AND (payload->>'revision')::integer = revision
        AND (payload->>'source_id')::uuid = source_id AND payload->>'environment' = environment)
);
CREATE TABLE IF NOT EXISTS platform_integration.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    source_id uuid NOT NULL REFERENCES platform_integration.sources(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    CHECK (payload ?& ARRAY['id', 'source_id']),
    CHECK ((payload->>'id')::uuid = id AND (payload->>'source_id')::uuid = source_id)
);
CREATE OR REPLACE FUNCTION platform_integration.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'integration history is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_integration.guard_source() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.id <> OLD.id OR NEW.revision <> OLD.revision + 1
       OR NEW.payload->'kind' IS DISTINCT FROM OLD.payload->'kind'
       OR NEW.payload->'created_at' IS DISTINCT FROM OLD.payload->'created_at' THEN
        RAISE EXCEPTION 'integration identity is immutable' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER immutable_binding BEFORE UPDATE OR DELETE ON platform_integration.bindings
FOR EACH ROW EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER immutable_binding_truncate BEFORE TRUNCATE ON platform_integration.bindings
FOR EACH STATEMENT EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER immutable_outbox BEFORE UPDATE OR DELETE ON platform_integration.outbox
FOR EACH ROW EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER immutable_outbox_truncate BEFORE TRUNCATE ON platform_integration.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_integration.reject_change();
CREATE OR REPLACE TRIGGER source_guard BEFORE UPDATE OR DELETE ON platform_integration.sources
FOR EACH ROW EXECUTE FUNCTION platform_integration.guard_source();
CREATE OR REPLACE TRIGGER source_truncate BEFORE TRUNCATE ON platform_integration.sources
FOR EACH STATEMENT EXECUTE FUNCTION platform_integration.reject_change();
