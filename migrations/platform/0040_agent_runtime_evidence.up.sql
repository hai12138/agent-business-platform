-- Additive TEST request/selected Query evidence aggregate; never automatic availability.
CREATE TABLE IF NOT EXISTS platform_agent.runtime_test_claims (
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_configurations(id) ON DELETE RESTRICT,
    configuration_revision bigint NOT NULL CHECK (configuration_revision>0),
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    model_evidence_hash text NOT NULL CHECK (model_evidence_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (configuration_id,actor_id,key),
    FOREIGN KEY (configuration_id,configuration_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision)
        ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'configuration_revision')::bigint=configuration_revision
        AND payload->>'configuration_digest'=configuration_digest
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash AND payload->>'model_evidence_hash'=model_evidence_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND payload->>'idempotency_key'=key AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
        AND payload->>'channel' IN ('web','h5')
        AND char_length(payload->>'user_input') BETWEEN 1 AND 16000
        AND jsonb_typeof(payload->'capabilities')='array'
        AND jsonb_array_length(payload->'capabilities')>0
        AND payload->'model_evidence'->>'pool'='agent_runtime'
        AND payload->'model_evidence'->>'task'='intent_classification'
        AND payload->'model_evidence'->>'environment'='TEST'
        AND payload->'model_evidence'->>'evidence_kind'='test_adapter'
        AND char_length(payload->'model_evidence'->>'adapter_id') BETWEEN 1 AND 200
        AND char_length(payload->'model_evidence'->>'adapter_version') BETWEEN 1 AND 200) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_test_attempts (
    id uuid PRIMARY KEY,
    claim_id uuid NOT NULL UNIQUE REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    claim_hash text NOT NULL CHECK (claim_hash ~ '^[a-f0-9]{64}$'),
    conversation_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'claim_id')::uuid=claim_id
        AND payload->>'claim_hash'=claim_hash AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_test_dispatches (
    claim_id uuid PRIMARY KEY REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    attempt_id uuid NOT NULL UNIQUE REFERENCES platform_agent.runtime_test_attempts(id) ON DELETE RESTRICT,
    invocation_id uuid NOT NULL UNIQUE REFERENCES platform_agent.invocations(id) ON DELETE RESTRICT,
    invocation_hash text NOT NULL CHECK (invocation_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    CHECK (((payload->>'claim_id')::uuid=claim_id AND (payload->>'attempt_id')::uuid=attempt_id
        AND (payload->>'invocation_id')::uuid=invocation_id AND payload->>'invocation_hash'=invocation_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_test_results (
    id uuid PRIMARY KEY,
    claim_id uuid NOT NULL UNIQUE REFERENCES platform_agent.runtime_test_dispatches(claim_id) ON DELETE RESTRICT,
    claim_hash text NOT NULL CHECK (claim_hash ~ '^[a-f0-9]{64}$'),
    attempt_id uuid NOT NULL UNIQUE REFERENCES platform_agent.runtime_test_attempts(id) ON DELETE RESTRICT,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    response_id uuid NOT NULL REFERENCES platform_conversation.assistant_responses(id) ON DELETE RESTRICT,
    response_hash text NOT NULL CHECK (response_hash ~ '^[a-f0-9]{64}$'),
    invocation_id uuid NOT NULL UNIQUE REFERENCES platform_agent.invocations(id) ON DELETE RESTRICT,
    invocation_hash text NOT NULL CHECK (invocation_hash ~ '^[a-f0-9]{64}$'),
    execution_id uuid NOT NULL,
    receipt_ref uuid NOT NULL,
    receipt_hash text NOT NULL CHECK (receipt_hash ~ '^[a-f0-9]{64}$'),
    model_evidence_hash text NOT NULL CHECK (model_evidence_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (invocation_id,execution_id,trace_id)
        REFERENCES platform_agent.invocations(id,execution_id,trace_id) ON DELETE RESTRICT,
    FOREIGN KEY (invocation_id,receipt_ref)
        REFERENCES platform_agent.query_receipts(invocation_id,result_ref) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'claim_id')::uuid=claim_id
        AND payload->>'claim_hash'=claim_hash AND (payload->>'attempt_id')::uuid=attempt_id
        AND (payload->>'conversation_id')::uuid=conversation_id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'response_id')::uuid=response_id AND payload->>'response_hash'=response_hash
        AND (payload->>'invocation_id')::uuid=invocation_id AND payload->>'invocation_hash'=invocation_hash
        AND (payload->>'execution_id')::uuid=execution_id AND (payload->>'receipt_ref')::uuid=receipt_ref
        AND payload->>'receipt_hash'=receipt_hash AND payload->>'model_evidence_hash'=model_evidence_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'state'='passed' AND payload->>'gateway_version'='1.1.0'
        AND payload->>'gateway_payload_sha256'='fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05'
        AND payload->>'gateway_result_hash' ~ '^[a-f0-9]{64}$'
        AND payload->'coverage'->>'kind'='selected_query'
        AND payload->'coverage'->>'channel' IN ('web','h5')
        AND jsonb_typeof(payload->'coverage'->'capability')='object') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_evidence_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    claim_id uuid NOT NULL REFERENCES platform_agent.runtime_test_claims(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN
        ('runtime.test_requested','runtime.test_started','runtime.test_prepared','runtime.test_passed')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (claim_id,operation),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'claim_id')::uuid=claim_id
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'trace_id')::uuid=trace_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.runtime_test_claim_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE configuration jsonb; version jsonb; capabilities jsonb;
BEGIN
    SELECT history.payload,agent.payload INTO configuration,version
    FROM platform_agent.runtime_configuration_revisions history
    JOIN platform_agent.runtime_configurations current_config ON current_config.id=history.configuration_id
    JOIN platform_agent.versions agent ON agent.id=NEW.agent_version_id
    WHERE history.configuration_id=NEW.configuration_id AND history.revision=NEW.configuration_revision
        AND history.digest=NEW.configuration_digest AND current_config.revision=history.revision
        AND current_config.digest=history.digest AND current_config.payload=history.payload
        AND current_config.agent_id=NEW.agent_id AND current_config.agent_version_id=NEW.agent_version_id
        AND current_config.agent_hash=NEW.agent_hash AND agent.agent_id=NEW.agent_id
        AND agent.hash=NEW.agent_hash;
    IF configuration IS NULL OR version IS NULL
        OR NOT ((configuration->'policy'->'channels') @> jsonb_build_array(NEW.payload->>'channel'))
        OR (NEW.payload->'capabilities') IS DISTINCT FROM version->'capabilities'
        OR (NEW.payload->'model_evidence'->'policy') IS DISTINCT FROM version->'configuration'->'model_policy'
        OR version->'configuration'->'model_policy' IS NULL
        OR version->'configuration'->'model_policy'='null'::jsonb
        OR version->'configuration'->'extra_knowledge' IS DISTINCT FROM '[]'::jsonb THEN
        RAISE EXCEPTION 'runtime test claim source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT COALESCE(jsonb_agg(payload ORDER BY position),'[]'::jsonb) INTO capabilities
    FROM platform_agent.version_capabilities WHERE version_id=NEW.agent_version_id;
    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'runtime test capability set mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_evidence_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_claims
        WHERE id=NEW.claim_id AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'runtime evidence event source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.operation='runtime.test_requested' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_test_claims WHERE id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz))
        OR (NEW.operation='runtime.test_started' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_test_attempts WHERE claim_id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz))
        OR (NEW.operation='runtime.test_prepared' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_test_dispatches WHERE claim_id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz))
        OR (NEW.operation='runtime.test_passed' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_test_results WHERE claim_id=NEW.claim_id
        AND created_at=(NEW.payload->>'occurred_at')::timestamptz)) THEN
        RAISE EXCEPTION 'runtime evidence event stage mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_test_attempt_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_claims claim
        JOIN platform_agent.runtime_configurations config ON config.id=claim.configuration_id
        JOIN platform_conversation.heads conversation ON conversation.id=NEW.conversation_id
        JOIN platform_conversation.turns turn ON turn.id=NEW.turn_id
        JOIN platform_conversation.messages message ON message.id=turn.message_id
        WHERE claim.id=NEW.claim_id AND claim.integrity_hash=NEW.claim_hash
        AND config.revision=claim.configuration_revision AND config.digest=claim.configuration_digest
        AND conversation.configuration_id=claim.configuration_id
        AND conversation.entry_revision=claim.configuration_revision AND conversation.entry_digest=claim.configuration_digest
        AND conversation.agent_id=claim.agent_id AND conversation.agent_version_id=claim.agent_version_id
        AND conversation.agent_hash=claim.agent_hash AND conversation.owner_id=claim.actor_id
        AND conversation.mode='candidate_test' AND conversation.status='active' AND conversation.revision=1
        AND conversation.channel=claim.payload->>'channel' AND conversation.key='agent-test:' || claim.id::text
        AND conversation.payload->>'trace_id'=claim.trace_id::text AND conversation.created_at>=claim.created_at
        AND turn.conversation_id=conversation.id AND turn.owner_id=claim.actor_id
        AND turn.agent_version_id=claim.agent_version_id AND turn.agent_hash=claim.agent_hash
        AND turn.status='accepted' AND turn.revision=1 AND turn.key='agent-test:' || claim.id::text
        AND turn.payload->>'trace_id'=claim.trace_id::text AND turn.created_at>=conversation.created_at
        AND message.payload->>'text'=claim.payload->>'user_input'
        AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
        AND NEW.created_at>=turn.created_at) THEN
        RAISE EXCEPTION 'runtime test attempt source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_test_dispatch_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_attempts attempt
        JOIN platform_agent.runtime_test_claims claim ON claim.id=attempt.claim_id
        JOIN platform_agent.runtime_configurations config ON config.id=claim.configuration_id
        JOIN platform_agent.invocations invocation ON invocation.id=NEW.invocation_id
        JOIN platform_conversation.assistant_responses response ON response.id=invocation.response_id
        WHERE attempt.id=NEW.attempt_id AND attempt.claim_id=NEW.claim_id
        AND config.revision=claim.configuration_revision AND config.digest=claim.configuration_digest
        AND invocation.integrity_hash=NEW.invocation_hash AND invocation.mode='query'
        AND invocation.conversation_id=attempt.conversation_id AND invocation.turn_id=attempt.turn_id
        AND invocation.owner_id=claim.actor_id AND invocation.agent_version_id=claim.agent_version_id
        AND invocation.agent_hash=claim.agent_hash AND invocation.trace_id=claim.trace_id
        AND invocation.key='agent-test:' || claim.id::text
        AND response.payload->'decision'->>'outcome'='single_match'
        AND jsonb_array_length(response.payload->'decision'->'choices')=1
        AND response.payload->'decision'->'choices'->0->>'kind'='Query'
        AND response.payload->'decision'->'choices'->0->'reference'=invocation.payload->'capability'
        AND claim.payload->'capabilities' @> jsonb_build_array(invocation.payload->'capability')
        AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
        AND NEW.created_at>=invocation.created_at) THEN
        RAISE EXCEPTION 'runtime test dispatch source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_test_result_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_dispatches dispatch
        JOIN platform_agent.runtime_test_attempts attempt ON attempt.id=dispatch.attempt_id
        JOIN platform_agent.runtime_test_claims claim ON claim.id=dispatch.claim_id
        JOIN platform_agent.runtime_configurations config ON config.id=claim.configuration_id
        JOIN platform_agent.invocations invocation ON invocation.id=dispatch.invocation_id
        JOIN platform_conversation.assistant_responses response ON response.id=invocation.response_id
        JOIN platform_agent.query_receipts receipt ON receipt.invocation_id=invocation.id
        WHERE dispatch.claim_id=NEW.claim_id AND dispatch.attempt_id=NEW.attempt_id
        AND dispatch.invocation_id=NEW.invocation_id AND dispatch.invocation_hash=NEW.invocation_hash
        AND claim.integrity_hash=NEW.claim_hash AND claim.model_evidence_hash=NEW.model_evidence_hash
        AND config.revision=claim.configuration_revision AND config.digest=claim.configuration_digest
        AND attempt.conversation_id=NEW.conversation_id AND attempt.turn_id=NEW.turn_id
        AND invocation.response_id=NEW.response_id AND invocation.response_hash=NEW.response_hash
        AND response.integrity_hash=NEW.response_hash AND invocation.integrity_hash=NEW.invocation_hash
        AND invocation.execution_id=NEW.execution_id AND invocation.trace_id=NEW.trace_id
        AND receipt.result_ref=NEW.receipt_ref AND receipt.integrity_hash=NEW.receipt_hash
        AND receipt.payload->>'mode'='query' AND receipt.payload->'result'->>'kind'='query'
        AND NEW.payload->'coverage'->'capability'=invocation.payload->'capability'
        AND NEW.payload->'coverage'->>'channel'=claim.payload->>'channel'
        AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
        AND NEW.created_at>=dispatch.created_at) THEN
        RAISE EXCEPTION 'runtime test result source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_test_stage_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE required_operation text;
BEGIN
    required_operation := CASE TG_TABLE_NAME
        WHEN 'runtime_test_attempts' THEN 'runtime.test_started'
        WHEN 'runtime_test_dispatches' THEN 'runtime.test_prepared'
        WHEN 'runtime_test_results' THEN 'runtime.test_passed' END;
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_evidence_outbox
        WHERE claim_id=NEW.claim_id AND operation=required_operation
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'runtime test stage event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_test_claim_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_evidence_outbox
        WHERE claim_id=NEW.id AND operation='runtime.test_requested'
        AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id) THEN
        RAISE EXCEPTION 'runtime test claim event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER runtime_test_claim_source BEFORE INSERT ON platform_agent.runtime_test_claims
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_claim_source_guard();
CREATE OR REPLACE TRIGGER runtime_test_claim_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_test_claims
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_test_claim_truncate BEFORE TRUNCATE ON platform_agent.runtime_test_claims
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS runtime_test_claim_event ON platform_agent.runtime_test_claims;
CREATE CONSTRAINT TRIGGER runtime_test_claim_event AFTER INSERT ON platform_agent.runtime_test_claims
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.runtime_test_claim_event_complete();
CREATE OR REPLACE TRIGGER runtime_evidence_event_source BEFORE INSERT ON platform_agent.runtime_evidence_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_evidence_event_guard();
CREATE OR REPLACE TRIGGER runtime_evidence_event_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_evidence_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_evidence_event_truncate BEFORE TRUNCATE ON platform_agent.runtime_evidence_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_test_attempt_source BEFORE INSERT ON platform_agent.runtime_test_attempts
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_attempt_guard();
CREATE OR REPLACE TRIGGER runtime_test_attempt_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_test_attempts
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_test_attempt_truncate BEFORE TRUNCATE ON platform_agent.runtime_test_attempts
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS runtime_test_attempt_event ON platform_agent.runtime_test_attempts;
CREATE CONSTRAINT TRIGGER runtime_test_attempt_event AFTER INSERT ON platform_agent.runtime_test_attempts
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_stage_event_complete();
CREATE OR REPLACE TRIGGER runtime_test_dispatch_source BEFORE INSERT ON platform_agent.runtime_test_dispatches
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_dispatch_guard();
CREATE OR REPLACE TRIGGER runtime_test_dispatch_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_test_dispatches
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_test_dispatch_truncate BEFORE TRUNCATE ON platform_agent.runtime_test_dispatches
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS runtime_test_dispatch_event ON platform_agent.runtime_test_dispatches;
CREATE CONSTRAINT TRIGGER runtime_test_dispatch_event AFTER INSERT ON platform_agent.runtime_test_dispatches
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_stage_event_complete();
CREATE OR REPLACE TRIGGER runtime_test_result_source BEFORE INSERT ON platform_agent.runtime_test_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_result_guard();
CREATE OR REPLACE TRIGGER runtime_test_result_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_test_results
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_test_result_truncate BEFORE TRUNCATE ON platform_agent.runtime_test_results
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS runtime_test_result_event ON platform_agent.runtime_test_results;
CREATE CONSTRAINT TRIGGER runtime_test_result_event AFTER INSERT ON platform_agent.runtime_test_results
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_test_stage_event_complete();
