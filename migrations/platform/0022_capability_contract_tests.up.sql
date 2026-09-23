CREATE SCHEMA IF NOT EXISTS platform_capability_test;
CREATE TABLE IF NOT EXISTS platform_capability_test.runs (
    id uuid PRIMARY KEY,
    request_id uuid NOT NULL UNIQUE,
    capability_id uuid NOT NULL,
    capability_version integer NOT NULL,
    revision integer NOT NULL CHECK (revision>0),
    state text NOT NULL CHECK (state IN ('queued','dispatching','passed','failed','result_unknown','rejected')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    CHECK (payload ?& ARRAY['id','request_id','revision','state','contract','capability','actor','input']),
    CHECK ((payload->>'id')::uuid=id AND (payload->>'request_id')::uuid=request_id
        AND (payload->>'revision')::integer=revision AND payload->>'state'=state
        AND (payload->'capability'->>'capability_id')::uuid=capability_id
        AND (payload->'capability'->>'version')::integer=capability_version),
    FOREIGN KEY (capability_id,capability_version) REFERENCES platform_capability.catalog(id,version)
        ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS platform_capability_test.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid NOT NULL REFERENCES platform_capability_test.runs(id) ON DELETE RESTRICT,
    revision integer NOT NULL,
    operation text NOT NULL,
    payload jsonb NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS test_state_event
ON platform_capability_test.outbox(run_id,revision) WHERE operation <> 'test.late_observation';
CREATE OR REPLACE FUNCTION platform_capability_test.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'contract test evidence is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_capability_test.guard_run() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.id <> OLD.id OR NEW.request_id <> OLD.request_id
       OR NEW.revision <> OLD.revision+1
       OR (NEW.payload - ARRAY['revision','state','updated_at','output','observation']) IS DISTINCT FROM
          (OLD.payload - ARRAY['revision','state','updated_at','output','observation'])
       OR NOT ((OLD.state='queued' AND NEW.state IN ('dispatching','rejected'))
           OR (OLD.state='dispatching' AND NEW.state IN ('passed','failed','result_unknown'))) THEN
        RAISE EXCEPTION 'contract test transition prohibited' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER run_guard BEFORE UPDATE OR DELETE ON platform_capability_test.runs
FOR EACH ROW EXECUTE FUNCTION platform_capability_test.guard_run();
CREATE OR REPLACE TRIGGER run_truncate BEFORE TRUNCATE ON platform_capability_test.runs
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_test.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_capability_test.outbox
FOR EACH ROW EXECUTE FUNCTION platform_capability_test.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_capability_test.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability_test.reject_change();
