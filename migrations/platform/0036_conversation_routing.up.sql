-- Additive response-attempt lifecycle. No Business action/confirmation is implied.
ALTER TABLE platform_conversation.turns DROP CONSTRAINT IF EXISTS turns_status_check;
ALTER TABLE platform_conversation.turns ADD CONSTRAINT turns_status_check
    CHECK (status IN ('accepted','routing','completed','failed','cancelled'));
ALTER TABLE platform_conversation.turn_outbox DROP CONSTRAINT IF EXISTS turn_outbox_check;
ALTER TABLE platform_conversation.turn_outbox ADD CONSTRAINT turn_outbox_check
    CHECK (((payload->>'id')::uuid=id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'revision')::bigint=revision AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation' IN
            ('turn.accepted','turn.routing','turn.completed','turn.failed','turn.cancelled')) IS TRUE);

CREATE TABLE IF NOT EXISTS platform_conversation.routing_claims (
    id uuid PRIMARY KEY,
    turn_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    turn_revision bigint NOT NULL CHECK (turn_revision=2),
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    message_id uuid NOT NULL REFERENCES platform_conversation.messages(id) ON DELETE RESTRICT,
    input_hash text NOT NULL CHECK (input_hash ~ '^[a-f0-9]{64}$'),
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (id,turn_id,conversation_id,owner_id),
    FOREIGN KEY (turn_id,turn_revision)
        REFERENCES platform_conversation.turn_revisions(turn_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'turn_revision')::bigint=turn_revision
        AND (payload->>'conversation_id')::uuid=conversation_id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
        AND (payload->>'message_id')::uuid=message_id AND payload->>'input_hash'=input_hash
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'context_hash' ~ '^[a-f0-9]{64}$'
        AND payload->>'evidence_kind'='test_adapter' AND jsonb_typeof(payload->'allowed')='array') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_conversation.assistant_responses (
    id uuid PRIMARY KEY,
    claim_id uuid NOT NULL UNIQUE,
    turn_id uuid NOT NULL UNIQUE,
    turn_revision bigint NOT NULL CHECK (turn_revision=3),
    conversation_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (id,turn_id,conversation_id,owner_id),
    FOREIGN KEY (claim_id,turn_id,conversation_id,owner_id)
        REFERENCES platform_conversation.routing_claims(id,turn_id,conversation_id,owner_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (turn_id,turn_revision)
        REFERENCES platform_conversation.turn_revisions(turn_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'claim_id')::uuid=claim_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'turn_revision')::bigint=turn_revision
        AND (payload->>'conversation_id')::uuid=conversation_id AND (payload->>'owner_id')::uuid=owner_id
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'role'='assistant'
        AND payload->>'text_trust'='untrusted' AND char_length(payload->>'text') BETWEEN 1 AND 16000
        AND payload->>'evidence_kind'='test_adapter' AND payload->>'business_effect'='none'
        AND payload->'decision'->>'outcome' IN
            ('single_match','ambiguous','no_match','clarification_required')
        AND jsonb_typeof(payload->'decision'->'choices')='array') IS TRUE)
);

CREATE OR REPLACE FUNCTION platform_conversation.turn_source_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.status<>'accepted' OR NEW.revision<>1 OR NEW.created_at<>NEW.updated_at THEN
            RAISE EXCEPTION 'initial accepted turn required' USING ERRCODE='23514';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads
            WHERE id=NEW.conversation_id AND revision=NEW.conversation_revision AND status='active'
            AND owner_id=NEW.owner_id AND agent_version_id=NEW.agent_version_id AND agent_hash=NEW.agent_hash) THEN
            RAISE EXCEPTION 'current active conversation source required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.revision<>OLD.revision+1
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at'])
        OR NOT ((OLD.status='accepted' AND NEW.status IN ('routing','cancelled'))
            OR (OLD.status='routing' AND NEW.status IN ('completed','failed','cancelled'))) THEN
        RAISE EXCEPTION 'invalid turn revision transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.turn_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turn_revisions
        WHERE turn_id=NEW.turn_id AND revision=NEW.revision AND owner_id=NEW.actor_id
        AND payload->>'trace_id'=NEW.payload->>'trace_id'
        AND ((revision=1 AND payload->>'status'='accepted' AND NEW.payload->>'operation'='turn.accepted')
            OR (revision>1 AND payload->>'status' IN ('routing','completed','failed','cancelled')
                AND NEW.payload->>'operation'='turn.' || (payload->>'status')))) THEN
        RAISE EXCEPTION 'turn event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.routing_claim_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE item jsonb;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turns turn
        JOIN platform_agent.versions agent ON agent.id=turn.agent_version_id
        WHERE turn.id=NEW.turn_id AND turn.status='routing' AND turn.revision=NEW.turn_revision
        AND turn.conversation_id=NEW.conversation_id AND turn.owner_id=NEW.owner_id
        AND turn.agent_version_id=NEW.agent_version_id AND turn.agent_hash=NEW.agent_hash
        AND agent.hash=NEW.agent_hash AND turn.message_id=NEW.message_id AND turn.input_hash=NEW.input_hash
        AND turn.payload->>'trace_id'=NEW.payload->>'trace_id'
        AND turn.updated_at=(NEW.payload->>'created_at')::timestamptz) THEN
        RAISE EXCEPTION 'routing claim source mismatch' USING ERRCODE='23514';
    END IF;
    FOR item IN SELECT value FROM jsonb_array_elements(NEW.payload->'allowed') LOOP
        IF NOT EXISTS (SELECT 1 FROM platform_agent.version_capabilities
            WHERE version_id=NEW.agent_version_id AND payload=item) THEN
            RAISE EXCEPTION 'routing claim selected source mismatch' USING ERRCODE='23514';
        END IF;
    END LOOP;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.routing_response_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE allowed jsonb; item jsonb;
BEGIN
    SELECT claim.payload->'allowed' INTO allowed
    FROM platform_conversation.routing_claims claim
    JOIN platform_conversation.turns turn ON turn.id=claim.turn_id
    WHERE claim.id=NEW.claim_id AND claim.turn_id=NEW.turn_id
        AND claim.conversation_id=NEW.conversation_id AND claim.owner_id=NEW.owner_id
        AND turn.status='completed' AND turn.revision=NEW.turn_revision
        AND turn.updated_at=(NEW.payload->>'created_at')::timestamptz;
    IF allowed IS NULL THEN
        RAISE EXCEPTION 'routing response source mismatch' USING ERRCODE='23514';
    END IF;
    FOR item IN SELECT value FROM jsonb_array_elements(NEW.payload->'decision'->'choices') LOOP
        IF NOT allowed @> jsonb_build_array(item->'reference') THEN
            RAISE EXCEPTION 'routing response selection mismatch' USING ERRCODE='23514';
        END IF;
    END LOOP;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.routing_turn_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IN ('routing','completed','failed')
        OR (TG_OP='UPDATE' AND OLD.status='routing' AND NEW.status='cancelled') THEN
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.routing_claims WHERE turn_id=NEW.id) THEN
            RAISE EXCEPTION 'durable routing claim required' USING ERRCODE='23514';
        END IF;
    END IF;
    IF NEW.status='completed' AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.assistant_responses
        WHERE turn_id=NEW.id AND turn_revision=NEW.revision
    ) THEN
        RAISE EXCEPTION 'completed routing response required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS routing_turn_completion ON platform_conversation.turns;
CREATE CONSTRAINT TRIGGER routing_turn_completion AFTER INSERT OR UPDATE ON platform_conversation.turns
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_conversation.routing_turn_guard();
CREATE OR REPLACE TRIGGER routing_claim_source BEFORE INSERT ON platform_conversation.routing_claims
FOR EACH ROW EXECUTE FUNCTION platform_conversation.routing_claim_guard();
CREATE OR REPLACE TRIGGER routing_claim_change BEFORE UPDATE OR DELETE ON platform_conversation.routing_claims
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER routing_claim_truncate BEFORE TRUNCATE ON platform_conversation.routing_claims
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER routing_response_source BEFORE INSERT ON platform_conversation.assistant_responses
FOR EACH ROW EXECUTE FUNCTION platform_conversation.routing_response_guard();
CREATE OR REPLACE TRIGGER routing_response_change BEFORE UPDATE OR DELETE ON platform_conversation.assistant_responses
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER routing_response_truncate BEFORE TRUNCATE ON platform_conversation.assistant_responses
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
