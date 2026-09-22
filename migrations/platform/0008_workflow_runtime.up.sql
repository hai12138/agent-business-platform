-- S3 TEST Runtime owns these facts; engine identifiers are bindings, never platform keys.
CREATE SCHEMA IF NOT EXISTS platform_runtime;
CREATE TABLE IF NOT EXISTS platform_runtime.deployments (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment = 'TEST'),
    snapshot_hash text NOT NULL CHECK (snapshot_hash ~ '^[0-9a-f]{64}$'),
    artifact_hash text NOT NULL CHECK (artifact_hash ~ '^[0-9a-f]{64}$'),
    process_key text NOT NULL UNIQUE,
    artifact text NOT NULL,
    engine_deployment_id text UNIQUE,
    definition_id text UNIQUE,
    created_at timestamptz NOT NULL,
    CHECK ((engine_deployment_id IS NULL) = (definition_id IS NULL))
);
CREATE TABLE IF NOT EXISTS platform_runtime.instances (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    deployment_id uuid NOT NULL REFERENCES platform_runtime.deployments(id) ON DELETE RESTRICT,
    definition_id text NOT NULL,
    process_instance_id text UNIQUE,
    applicant_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    source text NOT NULL CHECK (source IN ('api', 'admin_test')),
    fields jsonb NOT NULL CHECK (jsonb_typeof(fields) = 'object'),
    business_status_id uuid NOT NULL,
    workflow_state text NOT NULL CHECK (workflow_state IN ('starting', 'running', 'completed', 'cancelled', 'intervention_required')),
    integration_status text NOT NULL CHECK (integration_status IN ('pending', 'succeeded', 'failed', 'outcome_unknown')),
    revision integer NOT NULL CHECK (revision > 0),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_runtime.commands (
    id uuid PRIMARY KEY,
    target_id uuid NOT NULL,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind IN ('deploy', 'start')),
    key text NOT NULL CHECK (length(key) BETWEEN 1 AND 160),
    request_hash text NOT NULL CHECK (request_hash ~ '^[0-9a-f]{64}$'),
    state text NOT NULL CHECK (state IN ('pending', 'dispatching', 'succeeded', 'failed', 'outcome_unknown')),
    revision integer NOT NULL CHECK (revision > 0),
    error_code text,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    UNIQUE (actor_id, key)
);
CREATE TABLE IF NOT EXISTS platform_runtime.events (
    id uuid PRIMARY KEY,
    aggregate_id uuid NOT NULL,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    event_type text NOT NULL,
    revision integer NOT NULL,
    command_id uuid NOT NULL REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_runtime.outbox (
    event_id uuid PRIMARY KEY REFERENCES platform_runtime.events(id) ON DELETE RESTRICT
);
CREATE OR REPLACE FUNCTION platform_runtime.reject_evidence_change()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'runtime evidence is immutable' USING ERRCODE = 'P1008';
END;
$$;
CREATE OR REPLACE TRIGGER immutable_event BEFORE UPDATE OR DELETE ON platform_runtime.events
FOR EACH ROW EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE TRIGGER immutable_event_truncate BEFORE TRUNCATE ON platform_runtime.events
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE TRIGGER immutable_outbox BEFORE UPDATE OR DELETE ON platform_runtime.outbox
FOR EACH ROW EXECUTE FUNCTION platform_runtime.reject_evidence_change();
CREATE OR REPLACE TRIGGER immutable_outbox_truncate BEFORE TRUNCATE ON platform_runtime.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();

CREATE OR REPLACE FUNCTION platform_runtime.guard_deployment()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'deployment facts are retained' USING ERRCODE = 'P1008';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_business.versions
                   WHERE id = NEW.version_id AND business_id = NEW.business_id
                     AND hash = NEW.snapshot_hash) THEN
        RAISE EXCEPTION 'exact immutable version mapping required' USING ERRCODE = 'P1008';
    END IF;
    IF TG_OP = 'UPDATE' AND (
        ROW(NEW.id, NEW.business_id, NEW.version_id, NEW.environment, NEW.snapshot_hash,
            NEW.artifact_hash, NEW.process_key, NEW.artifact, NEW.created_at)
        IS DISTINCT FROM
        ROW(OLD.id, OLD.business_id, OLD.version_id, OLD.environment, OLD.snapshot_hash,
            OLD.artifact_hash, OLD.process_key, OLD.artifact, OLD.created_at)
        OR (OLD.definition_id IS NOT NULL AND
            ROW(NEW.definition_id, NEW.engine_deployment_id)
            IS DISTINCT FROM ROW(OLD.definition_id, OLD.engine_deployment_id))
    ) THEN
        RAISE EXCEPTION 'deployment mapping is immutable' USING ERRCODE = 'P1008';
    END IF;
    RETURN NEW;
END;
$$;
CREATE OR REPLACE TRIGGER deployment_guard BEFORE INSERT OR UPDATE OR DELETE
ON platform_runtime.deployments FOR EACH ROW EXECUTE FUNCTION platform_runtime.guard_deployment();
CREATE OR REPLACE TRIGGER immutable_deployment_truncate BEFORE TRUNCATE ON platform_runtime.deployments
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
