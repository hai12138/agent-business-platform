CREATE SCHEMA IF NOT EXISTS platform_discovery_job;
CREATE TABLE IF NOT EXISTS platform_discovery_job.jobs (
    id uuid PRIMARY KEY,
    request_id uuid NOT NULL UNIQUE,
    binding_id uuid NOT NULL,
    binding_revision integer NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    state text NOT NULL CHECK (state IN ('queued','running','completed','failed','rejected')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    FOREIGN KEY (binding_id,binding_revision) REFERENCES platform_integration.bindings(id,revision) ON DELETE RESTRICT,
    CHECK (payload ?& ARRAY['id','request_id','binding','actor','revision','state']),
    CHECK ((payload->>'id')::uuid=id AND (payload->>'request_id')::uuid=request_id
        AND (payload->'binding'->>'binding_id')::uuid=binding_id
        AND (payload->'binding'->>'revision')::integer=binding_revision
        AND (payload->>'revision')::integer=revision AND payload->>'state'=state)
);
CREATE TABLE IF NOT EXISTS platform_discovery_job.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id uuid NOT NULL REFERENCES platform_discovery_job.jobs(id) ON DELETE RESTRICT,
    revision integer NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (job_id,revision)
);
CREATE OR REPLACE FUNCTION platform_discovery_job.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'discovery job history immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_discovery_job.guard_job() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.revision <> OLD.revision+1
        OR (NEW.payload - ARRAY['revision','state','updated_at','result_id'])
            IS DISTINCT FROM (OLD.payload - ARRAY['revision','state','updated_at','result_id'])
        OR NOT ((OLD.state='queued' AND NEW.state IN ('running','rejected'))
            OR (OLD.state='running' AND NEW.state IN ('completed','failed','rejected'))) THEN
        RAISE EXCEPTION 'discovery job transition prohibited' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER job_guard BEFORE UPDATE OR DELETE ON platform_discovery_job.jobs
FOR EACH ROW EXECUTE FUNCTION platform_discovery_job.guard_job();
CREATE OR REPLACE TRIGGER job_truncate BEFORE TRUNCATE ON platform_discovery_job.jobs
FOR EACH STATEMENT EXECUTE FUNCTION platform_discovery_job.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_discovery_job.outbox
FOR EACH ROW EXECUTE FUNCTION platform_discovery_job.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_discovery_job.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_discovery_job.reject_change();
