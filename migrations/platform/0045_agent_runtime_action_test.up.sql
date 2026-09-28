-- Action TEST causes and actual forwarding observations; no passing result or availability.
-- Existing Query payloads, hashes, tables and enforcement remain unchanged.
CREATE TABLE IF NOT EXISTS platform_agent.runtime_action_test_selections (
    claim_id uuid PRIMARY KEY REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    claim_hash text NOT NULL CHECK (claim_hash ~ '^[a-f0-9]{64}$'),
    attempt_id uuid NOT NULL UNIQUE REFERENCES platform_agent.runtime_test_attempts(id) ON DELETE RESTRICT,
    offer_id uuid NOT NULL UNIQUE,
    offer_hash text NOT NULL CHECK (offer_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (claim_id,integrity_hash),
    FOREIGN KEY (offer_id,offer_hash) REFERENCES platform_agent.action_offers(id,integrity_hash) ON DELETE RESTRICT,
    CHECK (((payload->>'claim_id')::uuid=claim_id AND payload->>'claim_hash'=claim_hash
        AND (payload->>'attempt_id')::uuid=attempt_id AND (payload->>'offer_id')::uuid=offer_id
        AND payload->>'offer_hash'=offer_hash AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_action_test_confirmations (
    claim_id uuid PRIMARY KEY,
    selection_hash text NOT NULL CHECK (selection_hash ~ '^[a-f0-9]{64}$'),
    invocation_id uuid NOT NULL UNIQUE REFERENCES platform_agent.action_confirmations(id) ON DELETE RESTRICT,
    invocation_hash text NOT NULL CHECK (invocation_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (claim_id,integrity_hash),
    FOREIGN KEY (claim_id,selection_hash)
        REFERENCES platform_agent.runtime_action_test_selections(claim_id,integrity_hash) ON DELETE RESTRICT,
    CHECK (((payload->>'claim_id')::uuid=claim_id AND payload->>'selection_hash'=selection_hash
        AND (payload->>'invocation_id')::uuid=invocation_id AND payload->>'invocation_hash'=invocation_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_action_test_deliveries (
    claim_id uuid PRIMARY KEY,
    attempt_id uuid NOT NULL UNIQUE REFERENCES platform_agent.runtime_test_attempts(id) ON DELETE RESTRICT,
    confirmation_hash text NOT NULL CHECK (confirmation_hash ~ '^[a-f0-9]{64}$'),
    invocation_id uuid NOT NULL UNIQUE REFERENCES platform_agent.action_confirmations(id) ON DELETE RESTRICT,
    invocation_hash text NOT NULL CHECK (invocation_hash ~ '^[a-f0-9]{64}$'),
    execution_link_id uuid NOT NULL UNIQUE,
    execution_link_hash text NOT NULL CHECK (execution_link_hash ~ '^[a-f0-9]{64}$'),
    command_id uuid NOT NULL UNIQUE,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (claim_id,confirmation_hash)
        REFERENCES platform_agent.runtime_action_test_confirmations(claim_id,integrity_hash) ON DELETE RESTRICT,
    FOREIGN KEY (execution_link_id,invocation_id,command_id)
        REFERENCES platform_agent.action_executions(id,invocation_id,command_id) ON DELETE RESTRICT,
    CHECK (((payload->>'claim_id')::uuid=claim_id AND (payload->>'attempt_id')::uuid=attempt_id
        AND payload->>'confirmation_hash'=confirmation_hash
        AND (payload->>'invocation_id')::uuid=invocation_id AND payload->>'invocation_hash'=invocation_hash
        AND (payload->>'execution_link_id')::uuid=execution_link_id
        AND payload->>'execution_link_hash'=execution_link_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'gateway_version'='1.1.0'
        AND payload->>'gateway_payload_sha256'='fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05'
        AND payload->>'gateway_result_hash' ~ '^[a-f0-9]{64}$'
        AND payload->>'receipt_hash' ~ '^[a-f0-9]{64}$'
        AND payload->'receipt'->>'contract'='platform-agent-invocation/1'
        AND payload->'receipt'->>'mode'='action'
        AND (payload->'receipt'->>'invocation_ref')::uuid=invocation_id
        AND (payload->'receipt'->>'trace_id')::uuid=trace_id
        AND (payload->'receipt'->>'result_ref')::uuid=execution_link_id
        AND payload->'receipt'->'result'->>'kind'='action'
        AND (payload->'receipt'->'result'->>'command_ref')::uuid=command_id
        AND payload->'receipt'->'result'->>'state' IN
            ('pending','dispatching','succeeded','failed','outcome_unknown')) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_action_test_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    claim_id uuid NOT NULL REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN
        ('runtime.action_test_offered','runtime.action_test_confirmed','runtime.action_test_delivered')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (claim_id,operation),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'claim_id')::uuid=claim_id
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.runtime_action_test_selection_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_test_claims claim
        JOIN platform_agent.runtime_configurations configuration ON configuration.id=claim.configuration_id
        JOIN platform_agent.runtime_test_attempts attempt ON attempt.claim_id=claim.id
        JOIN platform_agent.action_offers offer ON offer.id=NEW.offer_id
        JOIN platform_conversation.assistant_responses response ON response.id=offer.response_id
        WHERE claim.id=NEW.claim_id AND claim.integrity_hash=NEW.claim_hash
        AND configuration.revision=claim.configuration_revision AND configuration.digest=claim.configuration_digest
        AND attempt.id=NEW.attempt_id AND attempt.claim_hash=claim.integrity_hash
        AND offer.integrity_hash=NEW.offer_hash AND offer.conversation_id=attempt.conversation_id
        AND offer.turn_id=attempt.turn_id AND offer.owner_id=claim.actor_id
        AND offer.agent_version_id=claim.agent_version_id AND offer.agent_hash=claim.agent_hash
        AND offer.payload->>'trace_id'=claim.trace_id::text
        AND response.integrity_hash=offer.response_hash
        AND response.payload->'decision'->>'outcome' IN ('single_match','ambiguous')
        AND response.payload->'decision'->'requires_confirmation'='true'::jsonb
        AND response.payload->'decision'->'choices' @> jsonb_build_array(
            jsonb_build_object('kind','Action','reference',offer.payload->'capability'))
        AND claim.payload->'capabilities' @> jsonb_build_array(offer.payload->'capability')
        AND claim.actor_id=NEW.actor_id AND attempt.actor_id=NEW.actor_id
        AND claim.trace_id=NEW.trace_id AND attempt.trace_id=NEW.trace_id
        AND NEW.created_at>=(offer.payload->>'created_at')::timestamptz
    ) OR EXISTS (SELECT 1 FROM platform_agent.runtime_test_dispatches WHERE claim_id=NEW.claim_id) THEN
        RAISE EXCEPTION 'Action TEST selection source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_action_test_confirmation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_action_test_selections selection
        JOIN platform_agent.runtime_test_claims claim ON claim.id=selection.claim_id
        JOIN platform_agent.runtime_configurations configuration ON configuration.id=claim.configuration_id
        JOIN platform_agent.runtime_test_attempts attempt ON attempt.id=selection.attempt_id
        JOIN platform_agent.action_confirmations invocation ON invocation.id=NEW.invocation_id
        WHERE selection.claim_id=NEW.claim_id AND selection.integrity_hash=NEW.selection_hash
        AND configuration.revision=claim.configuration_revision AND configuration.digest=claim.configuration_digest
        AND invocation.offer_id=selection.offer_id AND invocation.offer_hash=selection.offer_hash
        AND invocation.integrity_hash=NEW.invocation_hash AND invocation.owner_id=claim.actor_id
        AND invocation.conversation_id=attempt.conversation_id AND invocation.turn_id=attempt.turn_id
        AND invocation.payload->>'agent_version_id'=claim.agent_version_id::text
        AND invocation.payload->>'agent_hash'=claim.agent_hash
        AND invocation.payload->>'trace_id'=claim.trace_id::text
        AND invocation.payload->'request'->'confirmed'='true'::jsonb
        AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
        AND NEW.created_at>=(invocation.payload->>'created_at')::timestamptz
    ) THEN
        RAISE EXCEPTION 'Action TEST confirmation source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_action_test_delivery_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_action_test_confirmations confirmation
        JOIN platform_agent.runtime_action_test_selections selection ON selection.claim_id=confirmation.claim_id
        JOIN platform_agent.runtime_test_claims claim ON claim.id=selection.claim_id
        JOIN platform_agent.runtime_configurations configuration ON configuration.id=claim.configuration_id
        JOIN platform_agent.runtime_test_attempts attempt ON attempt.id=selection.attempt_id
        JOIN platform_agent.action_confirmations invocation ON invocation.id=confirmation.invocation_id
        JOIN platform_agent.action_executions execution ON execution.invocation_id=invocation.id
        JOIN platform_runtime.commands command ON command.id=execution.command_id
        JOIN platform_runtime.command_admissions admission ON admission.command_id=command.id
        WHERE confirmation.claim_id=NEW.claim_id AND confirmation.integrity_hash=NEW.confirmation_hash
        AND confirmation.selection_hash=selection.integrity_hash
        AND configuration.revision=claim.configuration_revision AND configuration.digest=claim.configuration_digest
        AND attempt.id=NEW.attempt_id AND attempt.claim_id=claim.id AND attempt.claim_hash=claim.integrity_hash
        AND invocation.id=NEW.invocation_id AND invocation.integrity_hash=NEW.invocation_hash
        AND confirmation.invocation_hash=invocation.integrity_hash
        AND invocation.offer_id=selection.offer_id AND invocation.offer_hash=selection.offer_hash
        AND invocation.conversation_id=attempt.conversation_id AND invocation.turn_id=attempt.turn_id
        AND invocation.owner_id=claim.actor_id AND invocation.payload->>'trace_id'=claim.trace_id::text
        AND execution.id=NEW.execution_link_id AND execution.integrity_hash=NEW.execution_link_hash
        AND execution.offer_id=selection.offer_id AND execution.owner_id=claim.actor_id
        AND execution.payload->>'invocation_hash'=invocation.integrity_hash
        AND execution.payload->>'trace_id'=claim.trace_id::text
        AND command.id=NEW.command_id AND command.actor_id=claim.actor_id AND command.trace_id=claim.trace_id
        AND command.request_hash=execution.payload->>'command_hash'
        AND command.business_id=(invocation.payload->'capability'->>'business_id')::uuid
        AND command.version_id=(invocation.payload->'capability'->>'business_version_id')::uuid
        AND admission.authority='conversation_action' AND admission.reference_id=invocation.id
        AND NEW.payload->'receipt'->>'execution_id'=invocation.execution_id::text
        AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
        AND NEW.created_at>=(execution.payload->>'created_at')::timestamptz
    ) THEN
        RAISE EXCEPTION 'Action TEST delivery source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_action_test_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_claims
        WHERE id=NEW.claim_id AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id)
        OR (NEW.operation='runtime.action_test_offered' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_action_test_selections WHERE claim_id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz))
        OR (NEW.operation='runtime.action_test_confirmed' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_action_test_confirmations WHERE claim_id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz))
        OR (NEW.operation='runtime.action_test_delivered' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_action_test_deliveries WHERE claim_id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz)) THEN
        RAISE EXCEPTION 'Action TEST event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_action_test_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE required_operation text;
BEGIN
    required_operation := CASE TG_TABLE_NAME
        WHEN 'runtime_action_test_selections' THEN 'runtime.action_test_offered'
        WHEN 'runtime_action_test_confirmations' THEN 'runtime.action_test_confirmed'
        WHEN 'runtime_action_test_deliveries' THEN 'runtime.action_test_delivered'
        ELSE NULL END;
    IF required_operation IS NULL OR NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_action_test_outbox
        WHERE claim_id=NEW.claim_id AND operation=required_operation
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id
        AND (payload->>'occurred_at')::timestamptz=NEW.created_at
    ) THEN
        RAISE EXCEPTION 'atomic Action TEST event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER runtime_action_test_selection_source BEFORE INSERT ON platform_agent.runtime_action_test_selections
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_selection_guard();
CREATE OR REPLACE TRIGGER runtime_action_test_confirmation_source BEFORE INSERT ON platform_agent.runtime_action_test_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_confirmation_guard();
CREATE OR REPLACE TRIGGER runtime_action_test_delivery_source BEFORE INSERT ON platform_agent.runtime_action_test_deliveries
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_delivery_guard();
CREATE OR REPLACE TRIGGER runtime_action_test_event_source BEFORE INSERT ON platform_agent.runtime_action_test_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_event_guard();
CREATE OR REPLACE TRIGGER runtime_action_test_selection_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_action_test_selections
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_selection_truncate BEFORE TRUNCATE ON platform_agent.runtime_action_test_selections
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_confirmation_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_action_test_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_confirmation_truncate BEFORE TRUNCATE ON platform_agent.runtime_action_test_confirmations
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_delivery_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_action_test_deliveries
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_delivery_truncate BEFORE TRUNCATE ON platform_agent.runtime_action_test_deliveries
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_event_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_action_test_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_action_test_event_truncate BEFORE TRUNCATE ON platform_agent.runtime_action_test_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS runtime_action_test_selection_complete ON platform_agent.runtime_action_test_selections;
CREATE CONSTRAINT TRIGGER runtime_action_test_selection_complete AFTER INSERT ON platform_agent.runtime_action_test_selections
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_event_complete();
DROP TRIGGER IF EXISTS runtime_action_test_confirmation_complete ON platform_agent.runtime_action_test_confirmations;
CREATE CONSTRAINT TRIGGER runtime_action_test_confirmation_complete AFTER INSERT ON platform_agent.runtime_action_test_confirmations
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_event_complete();
DROP TRIGGER IF EXISTS runtime_action_test_delivery_complete ON platform_agent.runtime_action_test_deliveries;
CREATE CONSTRAINT TRIGGER runtime_action_test_delivery_complete AFTER INSERT ON platform_agent.runtime_action_test_deliveries
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_action_test_event_complete();
