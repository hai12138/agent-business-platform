-- A-2: agents write to external systems through published Business Action capabilities.
-- (a) conversation executions link a confirmation to its capability invocation;
-- (b) candidate-test evidence for enterprise Actions, registered in execution_evidence.
CREATE TABLE IF NOT EXISTS platform_agent.enterprise_action_executions (
    id uuid PRIMARY KEY,
    invocation_id uuid NOT NULL UNIQUE,
    offer_id uuid NOT NULL,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    capability_invocation_id uuid NOT NULL UNIQUE
        REFERENCES platform_capability_runtime.invocations(id) ON DELETE RESTRICT,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (invocation_id,offer_id)
        REFERENCES platform_agent.action_confirmations(id,offer_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'invocation_id')::uuid=invocation_id
        AND (payload->>'offer_id')::uuid=offer_id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'capability_invocation_id')::uuid=capability_invocation_id
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.enterprise_action_execution_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_confirmations confirmation
        JOIN platform_agent.action_offers offer ON offer.id=confirmation.offer_id
        JOIN platform_capability_runtime.invocations capability
            ON capability.id=NEW.capability_invocation_id
        WHERE confirmation.id=NEW.invocation_id AND confirmation.offer_id=NEW.offer_id
        AND confirmation.owner_id=NEW.owner_id
        AND capability.payload->'command'->>'origin'='conversation_action'
        AND capability.payload->'command'->>'idempotency_key'
            ='conversation-action:'||confirmation.id::text
        AND (capability.payload->'command'->>'initiated_by')::uuid=NEW.owner_id
        AND (capability.payload->'command'->'conversation_action'->>'confirmation_id')::uuid
            =confirmation.id
        AND (capability.payload->'command'->'conversation_action'->>'offer_id')::uuid=offer.id
        AND (capability.payload->'command'->'conversation_action'->>'conversation_id')::uuid
            =confirmation.conversation_id
        AND (capability.payload->'command'->>'business_id')::uuid
            =(offer.payload->'capability'->>'business_id')::uuid
        AND (capability.payload->'command'->>'business_version_id')::uuid
            =(offer.payload->'capability'->>'business_version_id')::uuid) THEN
        RAISE EXCEPTION 'enterprise Action execution source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER enterprise_action_execution_source
BEFORE INSERT ON platform_agent.enterprise_action_executions
FOR EACH ROW EXECUTE FUNCTION platform_agent.enterprise_action_execution_source_guard();
CREATE OR REPLACE TRIGGER enterprise_action_execution_change
BEFORE UPDATE OR DELETE ON platform_agent.enterprise_action_executions
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER enterprise_action_execution_truncate
BEFORE TRUNCATE ON platform_agent.enterprise_action_executions
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();

CREATE TABLE IF NOT EXISTS platform_publication.enterprise_action_executions (
    id uuid PRIMARY KEY REFERENCES platform_capability_runtime.invocations(id) ON DELETE RESTRICT,
    candidate_id uuid NOT NULL REFERENCES platform_publication.candidates(id),
    digest text NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (id,candidate_id,digest),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND payload->>'digest'=digest AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'invocation_state' IN ('verified','result_unknown','failed','rejected')) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_publication.enterprise_action_execution_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_capability_runtime.invocations capability
        JOIN platform_publication.candidates candidate ON candidate.id=NEW.candidate_id
        WHERE capability.id=NEW.id
        AND capability.payload->'command'->>'origin'='publication_test'
        AND (capability.payload->'command'->'publication_test'->>'candidate_id')::uuid
            =NEW.candidate_id
        AND (capability.payload->'command'->>'initiated_by')::uuid=NEW.actor_id
        AND capability.payload->>'state'=NEW.payload->>'invocation_state'
        AND candidate.digest=NEW.digest) THEN
        RAISE EXCEPTION 'enterprise Action test evidence source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER enterprise_action_test_source
BEFORE INSERT ON platform_publication.enterprise_action_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.enterprise_action_execution_source_guard();
CREATE OR REPLACE TRIGGER enterprise_action_test_change
BEFORE UPDATE OR DELETE ON platform_publication.enterprise_action_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER enterprise_action_test_truncate
BEFORE TRUNCATE ON platform_publication.enterprise_action_executions
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();

ALTER TABLE platform_publication.execution_evidence
    ADD COLUMN IF NOT EXISTS enterprise_action_id uuid;
ALTER TABLE platform_publication.execution_evidence
    DROP CONSTRAINT IF EXISTS execution_evidence_enterprise_action_fkey;
ALTER TABLE platform_publication.execution_evidence
    ADD CONSTRAINT execution_evidence_enterprise_action_fkey
    FOREIGN KEY (enterprise_action_id,candidate_id,digest)
    REFERENCES platform_publication.enterprise_action_executions(id,candidate_id,digest);
ALTER TABLE platform_publication.execution_evidence DROP CONSTRAINT IF EXISTS execution_evidence_check;
ALTER TABLE platform_publication.execution_evidence ADD CONSTRAINT execution_evidence_check
    CHECK (((kind='query' AND query_id=id AND action_id IS NULL AND enterprise_action_id IS NULL)
        OR (kind='action' AND action_id=id AND query_id IS NULL AND enterprise_action_id IS NULL)
        OR (kind='action' AND enterprise_action_id=id AND action_id IS NULL AND query_id IS NULL)
        ) IS TRUE);
CREATE OR REPLACE FUNCTION platform_publication.execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_publication.candidates
        WHERE id=NEW.candidate_id AND lower(payload->'declaration'->>'kind')=NEW.kind)
        OR NOT (EXISTS (SELECT 1 FROM platform_publication.query_executions
            WHERE id=NEW.query_id AND actor_id=NEW.actor_id)
        OR EXISTS (SELECT 1 FROM platform_publication.action_executions
            WHERE id=NEW.action_id AND actor_id=NEW.actor_id)
        OR EXISTS (SELECT 1 FROM platform_publication.enterprise_action_executions
            WHERE id=NEW.enterprise_action_id AND actor_id=NEW.actor_id)) THEN
        RAISE EXCEPTION 'execution evidence source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_publication.register_enterprise_action_execution()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO platform_publication.execution_evidence
        (id,candidate_id,digest,actor_id,kind,enterprise_action_id)
    VALUES (NEW.id,NEW.candidate_id,NEW.digest,NEW.actor_id,'action',NEW.id);
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER enterprise_action_execution_registry
AFTER INSERT ON platform_publication.enterprise_action_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.register_enterprise_action_execution();
