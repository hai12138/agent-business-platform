CREATE SCHEMA IF NOT EXISTS platform_capability_runtime;
CREATE TABLE IF NOT EXISTS platform_capability_runtime.invocations (
    id uuid PRIMARY KEY,
    deployment_id uuid NOT NULL,
    idempotency_key text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    state text NOT NULL CHECK (state IN
        ('queued','dispatching','awaiting_event','verified','result_unknown','failed','rejected')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    UNIQUE (deployment_id, idempotency_key),
    CHECK (payload ?& ARRAY['id','revision','state','command','fingerprint','created_at']),
    CHECK ((payload->>'id')::uuid = id AND (payload->>'revision')::integer = revision
        AND payload->>'state' = state
        AND (payload->'command'->>'deployment_id')::uuid = deployment_id
        AND payload->'command'->>'idempotency_key' = idempotency_key)
);
CREATE TABLE IF NOT EXISTS platform_capability_runtime.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    invocation_id uuid NOT NULL REFERENCES platform_capability_runtime.invocations(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    CHECK (payload ?& ARRAY['id','invocation_id']),
    CHECK ((payload->>'id')::uuid = id AND (payload->>'invocation_id')::uuid = invocation_id)
);
CREATE OR REPLACE FUNCTION platform_capability_runtime.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'invocation history is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_capability_runtime.guard_invocation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.id <> OLD.id OR NEW.revision <> OLD.revision + 1
       OR NEW.deployment_id <> OLD.deployment_id OR NEW.idempotency_key <> OLD.idempotency_key
       OR NEW.payload->'command' IS DISTINCT FROM OLD.payload->'command'
       OR NEW.payload->'fingerprint' IS DISTINCT FROM OLD.payload->'fingerprint'
       OR NEW.payload->'created_at' IS DISTINCT FROM OLD.payload->'created_at'
       OR NOT (
           (OLD.state = 'queued' AND NEW.state IN ('dispatching','rejected'))
           OR (OLD.state = 'dispatching' AND NEW.state IN
               ('verified','result_unknown','awaiting_event','failed'))
           OR (OLD.state IN ('result_unknown','awaiting_event') AND NEW.state IN ('verified','failed'))
       ) THEN
        RAISE EXCEPTION 'invocation transition prohibited' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER invocation_guard BEFORE UPDATE OR DELETE ON platform_capability_runtime.invocations
FOR EACH ROW EXECUTE FUNCTION platform_capability_runtime.guard_invocation();
CREATE OR REPLACE TRIGGER invocation_truncate BEFORE TRUNCATE ON platform_capability_runtime.invocations
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_runtime.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_capability_runtime.outbox
FOR EACH ROW EXECUTE FUNCTION platform_capability_runtime.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_capability_runtime.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_runtime.reject_change();
