-- Stored Query admission/receipts only; no Action or authorization grant is introduced.
CREATE TABLE IF NOT EXISTS platform_agent.invocations (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    response_id uuid NOT NULL,
    response_hash text NOT NULL CHECK (response_hash ~ '^[a-f0-9]{64}$'),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    publication_id uuid NOT NULL REFERENCES platform_publication.publications(id) ON DELETE RESTRICT,
    candidate_id uuid NOT NULL,
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    business_version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    business_hash text NOT NULL CHECK (business_hash ~ '^[a-f0-9]{64}$'),
    capability_id uuid NOT NULL,
    capability_version text NOT NULL CHECK (char_length(capability_version) BETWEEN 1 AND 200),
    mode text NOT NULL CHECK (mode='query'),
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
    execution_id uuid NOT NULL UNIQUE,
    request_id uuid NOT NULL,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (conversation_id,key),
    UNIQUE (id,execution_id,trace_id),
    FOREIGN KEY (response_id,turn_id,conversation_id,owner_id)
        REFERENCES platform_conversation.assistant_responses(id,turn_id,conversation_id,owner_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (agent_version_id,publication_id)
        REFERENCES platform_agent.version_capabilities(version_id,publication_id) ON DELETE RESTRICT,
    FOREIGN KEY (candidate_id,digest) REFERENCES platform_publication.candidates(id,digest)
        ON DELETE RESTRICT,
    FOREIGN KEY (candidate_id,business_version_id,capability_id)
        REFERENCES platform_publication.candidates(id,business_version_id,capability_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'response_id')::uuid=response_id
        AND payload->>'response_hash'=response_hash AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
        AND (payload->'capability'->>'publication_id')::uuid=publication_id
        AND (payload->'capability'->>'candidate_id')::uuid=candidate_id
        AND payload->'capability'->>'digest'=digest
        AND (payload->'capability'->>'business_id')::uuid=business_id
        AND (payload->'capability'->>'business_version_id')::uuid=business_version_id
        AND payload->'capability'->>'business_hash'=business_hash
        AND (payload->'capability'->>'capability_id')::uuid=capability_id
        AND payload->'capability'->>'capability_version'=capability_version
        AND payload->>'mode'=mode AND payload->'request'->>'idempotency_key'=key
        AND (payload->'request'->>'publication_id')::uuid=publication_id
        AND payload->>'request_hash'=request_hash AND (payload->>'execution_id')::uuid=execution_id
        AND (payload->>'request_id')::uuid=request_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.query_receipts (
    invocation_id uuid PRIMARY KEY REFERENCES platform_agent.invocations(id) ON DELETE RESTRICT,
    result_ref uuid NOT NULL UNIQUE,
    execution_id uuid NOT NULL,
    trace_id uuid NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (invocation_id,result_ref),
    FOREIGN KEY (invocation_id,execution_id,trace_id)
        REFERENCES platform_agent.invocations(id,execution_id,trace_id) ON DELETE RESTRICT,
    CHECK (((payload->>'invocation_ref')::uuid=invocation_id
        AND (payload->>'result_ref')::uuid=result_ref AND (payload->>'execution_id')::uuid=execution_id
        AND (payload->>'trace_id')::uuid=trace_id AND payload->>'mode'='query'
        AND payload->>'contract'='platform-agent-invocation/1'
        AND payload->'result'->>'kind'='query'
        AND jsonb_typeof(payload->'result'->'data')='object') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.invocation_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    invocation_id uuid NOT NULL REFERENCES platform_agent.invocations(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN ('agent_invocation.prepared','agent_invocation.receipted')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    result_ref uuid,
    payload jsonb NOT NULL,
    UNIQUE (invocation_id,operation),
    FOREIGN KEY (invocation_id,result_ref)
        REFERENCES platform_agent.query_receipts(invocation_id,result_ref) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'invocation_id')::uuid=invocation_id
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND (payload->>'result_ref')::uuid IS NOT DISTINCT FROM result_ref
        AND ((operation='agent_invocation.prepared' AND result_ref IS NULL)
            OR (operation='agent_invocation.receipted' AND result_ref IS NOT NULL))) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.invocation_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.assistant_responses response
        JOIN platform_conversation.turns turn ON turn.id=response.turn_id
        JOIN platform_agent.versions version ON version.id=turn.agent_version_id
        WHERE response.id=NEW.response_id AND response.integrity_hash=NEW.response_hash
        AND response.turn_id=NEW.turn_id AND response.conversation_id=NEW.conversation_id
        AND response.owner_id=NEW.owner_id AND turn.owner_id=NEW.owner_id
        AND turn.conversation_id=NEW.conversation_id AND turn.status='completed'
        AND turn.agent_version_id=NEW.agent_version_id AND turn.agent_hash=NEW.agent_hash
        AND version.hash=NEW.agent_hash
        AND response.payload->'decision'->>'outcome' IN ('single_match','ambiguous')
        AND EXISTS (SELECT 1 FROM jsonb_array_elements(response.payload->'decision'->'choices') choice
            WHERE choice->>'kind'='Query' AND choice->'reference'=NEW.payload->'capability')) THEN
        RAISE EXCEPTION 'invocation response source mismatch' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_agent.version_capabilities selected
        JOIN platform_publication.publications publication ON publication.id=selected.publication_id
        JOIN platform_publication.candidates candidate ON candidate.id=publication.candidate_id
        WHERE selected.version_id=NEW.agent_version_id AND selected.publication_id=NEW.publication_id
        AND selected.payload=NEW.payload->'capability' AND publication.candidate_id=NEW.candidate_id
        AND publication.digest=NEW.digest AND candidate.digest=NEW.digest
        AND candidate.business_id=NEW.business_id AND candidate.business_version_id=NEW.business_version_id
        AND candidate.payload->>'business_hash'=NEW.business_hash
        AND candidate.payload->'declaration'->>'kind'='Query'
        AND candidate.payload->'declaration'->>'version'=NEW.capability_version
        AND candidate.payload->'mapping'->>'operation' IN ('instances','instance','task')) THEN
        RAISE EXCEPTION 'invocation published capability source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.invocation_event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.invocations
        WHERE id=NEW.invocation_id AND owner_id=NEW.actor_id
        AND trace_id=(NEW.payload->>'trace_id')::uuid) THEN
        RAISE EXCEPTION 'invocation event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER invocation_source BEFORE INSERT ON platform_agent.invocations
FOR EACH ROW EXECUTE FUNCTION platform_agent.invocation_source_guard();
CREATE OR REPLACE TRIGGER invocation_change BEFORE UPDATE OR DELETE ON platform_agent.invocations
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER invocation_truncate BEFORE TRUNCATE ON platform_agent.invocations
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER query_receipt_change BEFORE UPDATE OR DELETE ON platform_agent.query_receipts
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER query_receipt_truncate BEFORE TRUNCATE ON platform_agent.query_receipts
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER invocation_event_source BEFORE INSERT ON platform_agent.invocation_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.invocation_event_guard();
CREATE OR REPLACE TRIGGER invocation_event_change BEFORE UPDATE OR DELETE ON platform_agent.invocation_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER invocation_event_truncate BEFORE TRUNCATE ON platform_agent.invocation_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
