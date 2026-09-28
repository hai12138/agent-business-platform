-- Explicit TEST deployment only. Installing this migration activates no Agent.
CREATE TABLE IF NOT EXISTS platform_agent.runtime_availability (
    configuration_id uuid PRIMARY KEY REFERENCES platform_agent.runtime_configurations(id) ON DELETE RESTRICT,
    configuration_revision bigint NOT NULL CHECK (configuration_revision>0),
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    claim_id uuid NOT NULL REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    claim_hash text NOT NULL CHECK (claim_hash ~ '^[a-f0-9]{64}$'),
    result_id uuid NOT NULL REFERENCES platform_agent.runtime_test_results(id) ON DELETE RESTRICT,
    result_hash text NOT NULL CHECK (result_hash ~ '^[a-f0-9]{64}$'),
    model_evidence_hash text NOT NULL CHECK (model_evidence_hash ~ '^[a-f0-9]{64}$'),
    enabled boolean NOT NULL,
    revision bigint NOT NULL CHECK (revision>0),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    changed_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (configuration_id,configuration_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'configuration_revision')::bigint=configuration_revision
        AND payload->>'configuration_digest'=configuration_digest
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash AND (payload->>'claim_id')::uuid=claim_id
        AND payload->>'claim_hash'=claim_hash AND (payload->>'result_id')::uuid=result_id
        AND payload->>'result_hash'=result_hash AND payload->>'model_evidence_hash'=model_evidence_hash
        AND (payload->>'enabled')::boolean=enabled AND (payload->>'revision')::bigint=revision
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'changed_at')::timestamptz=changed_at
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
        AND jsonb_typeof(payload->'capabilities')='array'
        AND jsonb_array_length(payload->'capabilities')>0) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_availability_revisions (
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_availability(configuration_id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    configuration_revision bigint NOT NULL,
    claim_id uuid NOT NULL REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    result_id uuid NOT NULL REFERENCES platform_agent.runtime_test_results(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    PRIMARY KEY (configuration_id,revision),
    FOREIGN KEY (configuration_id,configuration_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'revision')::bigint=revision
        AND (payload->>'configuration_revision')::bigint=configuration_revision
        AND (payload->>'claim_id')::uuid=claim_id AND (payload->>'result_id')::uuid=result_id
        AND (payload->>'actor_id')::uuid=actor_id AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_agent.runtime_availability'::regclass
        AND conname='availability_current_revision_fk') THEN
        ALTER TABLE platform_agent.runtime_availability ADD CONSTRAINT availability_current_revision_fk
        FOREIGN KEY (configuration_id,revision)
        REFERENCES platform_agent.runtime_availability_revisions(configuration_id,revision)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_agent.runtime_availability_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL,
    revision bigint NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (configuration_id,revision),
    FOREIGN KEY (configuration_id,revision)
        REFERENCES platform_agent.runtime_availability_revisions(configuration_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'revision')::bigint=revision AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id
        AND payload->>'operation' IN ('runtime.deployed','runtime.disabled')) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.availability_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 THEN
            RAISE EXCEPTION 'initial availability revision required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.configuration_id<>OLD.configuration_id OR NEW.agent_id<>OLD.agent_id
        OR NEW.agent_version_id<>OLD.agent_version_id OR NEW.agent_hash<>OLD.agent_hash
        OR NEW.revision<>OLD.revision+1 THEN
        RAISE EXCEPTION 'invalid availability transition' USING ERRCODE='23514';
    END IF;
    IF NOT NEW.enabled THEN
        IF TG_OP<>'UPDATE' OR
            (NEW.payload-ARRAY['enabled','revision','actor_id','trace_id','changed_at','integrity_hash'])
            IS DISTINCT FROM
            (OLD.payload-ARRAY['enabled','revision','actor_id','trace_id','changed_at','integrity_hash']) THEN
            RAISE EXCEPTION 'disable must retain deployment sources' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_configurations configuration
        JOIN platform_agent.runtime_configuration_revisions history
            ON history.configuration_id=configuration.id AND history.revision=configuration.revision
        JOIN platform_agent.versions agent ON agent.id=configuration.agent_version_id
        JOIN platform_agent.runtime_test_claims claim ON claim.id=NEW.claim_id
        JOIN platform_agent.runtime_test_results result ON result.id=NEW.result_id AND result.claim_id=claim.id
        JOIN platform_agent.runtime_test_attempts attempt ON attempt.id=result.attempt_id AND attempt.claim_id=claim.id
        JOIN platform_agent.runtime_test_dispatches dispatch ON dispatch.claim_id=claim.id
            AND dispatch.attempt_id=attempt.id AND dispatch.invocation_id=result.invocation_id
        JOIN platform_agent.invocations invocation ON invocation.id=result.invocation_id
        JOIN platform_agent.query_receipts receipt ON receipt.invocation_id=invocation.id
        WHERE configuration.id=NEW.configuration_id AND configuration.revision=NEW.configuration_revision
            AND configuration.digest=NEW.configuration_digest AND history.digest=configuration.digest
            AND history.payload=configuration.payload AND configuration.agent_id=NEW.agent_id
            AND configuration.agent_version_id=NEW.agent_version_id AND configuration.agent_hash=NEW.agent_hash
            AND agent.agent_id=NEW.agent_id AND agent.hash=NEW.agent_hash
            AND claim.configuration_id=configuration.id AND claim.configuration_revision=configuration.revision
            AND claim.configuration_digest=configuration.digest AND claim.agent_id=NEW.agent_id
            AND claim.agent_version_id=NEW.agent_version_id AND claim.agent_hash=NEW.agent_hash
            AND claim.integrity_hash=NEW.claim_hash AND claim.model_evidence_hash=NEW.model_evidence_hash
            AND result.integrity_hash=NEW.result_hash AND result.claim_hash=claim.integrity_hash
            AND result.model_evidence_hash=claim.model_evidence_hash
            AND NEW.payload->'capabilities'=claim.payload->'capabilities'
            AND claim.payload->'capabilities'=agent.payload->'capabilities'
            AND claim.payload->'model_evidence'->'policy'=agent.payload->'configuration'->'model_policy'
            AND attempt.claim_hash=claim.integrity_hash AND attempt.conversation_id=result.conversation_id
            AND attempt.turn_id=result.turn_id AND dispatch.invocation_hash=invocation.integrity_hash
            AND result.invocation_hash=invocation.integrity_hash AND result.response_id=invocation.response_id
            AND result.response_hash=invocation.response_hash AND result.execution_id=invocation.execution_id
            AND result.conversation_id=invocation.conversation_id AND result.turn_id=invocation.turn_id
            AND invocation.agent_version_id=claim.agent_version_id AND invocation.agent_hash=claim.agent_hash
            AND result.receipt_ref=receipt.result_ref AND result.receipt_hash=receipt.integrity_hash
            AND result.payload->'coverage'->'capability'=invocation.payload->'capability'
            AND result.payload->'coverage'->>'channel'=claim.payload->>'channel'
            AND attempt.actor_id=claim.actor_id AND dispatch.actor_id=claim.actor_id
            AND result.actor_id=claim.actor_id AND invocation.owner_id=claim.actor_id
            AND attempt.trace_id=claim.trace_id AND dispatch.trace_id=claim.trace_id
            AND result.trace_id=claim.trace_id AND invocation.trace_id=claim.trace_id
            AND NEW.changed_at>=result.created_at
    ) THEN
        RAISE EXCEPTION 'availability evidence source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.availability_revision_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_availability
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision
        AND integrity_hash=NEW.integrity_hash AND payload=NEW.payload) THEN
        RAISE EXCEPTION 'availability revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.availability_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_availability_revisions
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision AND actor_id=NEW.actor_id
        AND payload->>'trace_id'=NEW.trace_id::text
        AND payload->>'changed_at'=NEW.payload->>'occurred_at'
        AND NEW.payload->>'operation'=CASE WHEN (payload->>'enabled')::boolean
            THEN 'runtime.deployed' ELSE 'runtime.disabled' END) THEN
        RAISE EXCEPTION 'availability event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.availability_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_availability_outbox
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision AND actor_id=NEW.actor_id) THEN
        RAISE EXCEPTION 'availability event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER availability_source BEFORE INSERT OR UPDATE ON platform_agent.runtime_availability
FOR EACH ROW EXECUTE FUNCTION platform_agent.availability_source_guard();
CREATE OR REPLACE TRIGGER availability_delete BEFORE DELETE ON platform_agent.runtime_availability
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER availability_truncate BEFORE TRUNCATE ON platform_agent.runtime_availability
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER availability_revision_source BEFORE INSERT ON platform_agent.runtime_availability_revisions
FOR EACH ROW EXECUTE FUNCTION platform_agent.availability_revision_guard();
CREATE OR REPLACE TRIGGER availability_revision_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_availability_revisions
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER availability_revision_truncate BEFORE TRUNCATE ON platform_agent.runtime_availability_revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS availability_revision_complete ON platform_agent.runtime_availability_revisions;
CREATE CONSTRAINT TRIGGER availability_revision_complete AFTER INSERT ON platform_agent.runtime_availability_revisions
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.availability_event_complete();
CREATE OR REPLACE TRIGGER availability_event_source BEFORE INSERT ON platform_agent.runtime_availability_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.availability_event_guard();
CREATE OR REPLACE TRIGGER availability_event_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_availability_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER availability_event_truncate BEFORE TRUNCATE ON platform_agent.runtime_availability_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
