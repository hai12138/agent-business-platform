CREATE SCHEMA IF NOT EXISTS platform_capability_operation;
CREATE TABLE IF NOT EXISTS platform_capability_operation.operations (
    id uuid PRIMARY KEY,
    request_id uuid NOT NULL UNIQUE,
    invocation_id uuid NOT NULL REFERENCES platform_capability_runtime.invocations(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision > 0),
    state text NOT NULL CHECK (state IN ('queued','running','completed','unknown','rejected')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    CHECK (payload ?& ARRAY['id','request_id','invocation_id','kind','actor','expected_revision','revision','state']),
    CHECK ((payload->>'id')::uuid=id AND (payload->>'request_id')::uuid=request_id
        AND (payload->>'invocation_id')::uuid=invocation_id
        AND (payload->>'revision')::integer=revision AND payload->>'state'=state)
);
CREATE TABLE IF NOT EXISTS platform_capability_operation.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    operation_id uuid NOT NULL REFERENCES platform_capability_operation.operations(id) ON DELETE RESTRICT,
    revision integer NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (operation_id, revision)
);
CREATE OR REPLACE FUNCTION platform_capability_operation.reject_change()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'operation history immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_capability_operation.guard_operation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.revision <> OLD.revision+1
        OR (NEW.payload - ARRAY['revision','state','updated_at','result_invocation_id','result_state'])
            IS DISTINCT FROM
           (OLD.payload - ARRAY['revision','state','updated_at','result_invocation_id','result_state'])
        OR NOT ((OLD.state='queued' AND NEW.state IN ('running','rejected'))
            OR (OLD.state='running' AND NEW.state IN ('completed','unknown','rejected'))) THEN
        RAISE EXCEPTION 'operation transition prohibited' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER operation_guard BEFORE UPDATE OR DELETE ON platform_capability_operation.operations
FOR EACH ROW EXECUTE FUNCTION platform_capability_operation.guard_operation();
CREATE OR REPLACE TRIGGER operation_truncate BEFORE TRUNCATE ON platform_capability_operation.operations
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_operation.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_capability_operation.outbox
FOR EACH ROW EXECUTE FUNCTION platform_capability_operation.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_capability_operation.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_operation.reject_change();
