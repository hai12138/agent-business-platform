-- Conversation-owned offers and explicit Human confirmation only. No Runtime effect or grant.
CREATE TABLE IF NOT EXISTS platform_agent.action_offers (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    conversation_revision bigint NOT NULL CHECK (conversation_revision>0),
    turn_id uuid NOT NULL REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    response_id uuid NOT NULL,
    response_hash text NOT NULL CHECK (response_hash ~ '^[a-f0-9]{64}$'),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    publication_id uuid NOT NULL REFERENCES platform_publication.publications(id) ON DELETE RESTRICT,
    deployment_id uuid NOT NULL REFERENCES platform_runtime.deployments(id) ON DELETE RESTRICT,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (conversation_id,key),
    UNIQUE (id,integrity_hash),
    FOREIGN KEY (conversation_id,conversation_revision)
        REFERENCES platform_conversation.conversation_revisions(conversation_id,revision) ON DELETE RESTRICT,
    FOREIGN KEY (response_id,turn_id,conversation_id,owner_id)
        REFERENCES platform_conversation.assistant_responses(id,turn_id,conversation_id,owner_id) ON DELETE RESTRICT,
    FOREIGN KEY (agent_version_id,publication_id)
        REFERENCES platform_agent.version_capabilities(version_id,publication_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'conversation_revision')::bigint=conversation_revision
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'response_id')::uuid=response_id
        AND payload->>'response_hash'=response_hash AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
        AND (payload->'capability'->>'publication_id')::uuid=publication_id
        AND (payload->'request'->>'publication_id')::uuid=publication_id
        AND (payload->'request'->>'expected_conversation_revision')::bigint=conversation_revision
        AND (payload->'request'->'target'->>'deployment_id')::uuid=deployment_id
        AND payload->'request'->'target'->>'kind'='start'
        AND jsonb_typeof(payload->'request'->'fields')='object'
        AND payload->'request'->>'idempotency_key'=key
        AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'projection_hash' ~ '^[a-f0-9]{64}$'
        AND payload->>'request_hash' ~ '^[a-f0-9]{64}$') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.action_confirmations (
    id uuid PRIMARY KEY,
    offer_id uuid NOT NULL UNIQUE,
    offer_hash text NOT NULL,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    execution_id uuid NOT NULL UNIQUE,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (conversation_id,key),
    UNIQUE (id,offer_id),
    FOREIGN KEY (offer_id,offer_hash) REFERENCES platform_agent.action_offers(id,integrity_hash) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'offer_id')::uuid=offer_id
        AND payload->>'offer_hash'=offer_hash AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'owner_id')::uuid=owner_id
        AND payload->>'mode'='action' AND (payload->>'execution_id')::uuid=execution_id
        AND payload->'request'->>'idempotency_key'=key
        AND payload->'request'->>'offer_hash'=offer_hash
        AND payload->'request'->'confirmed'='true'::jsonb
        AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'request_hash' ~ '^[a-f0-9]{64}$') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.action_confirmation_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    offer_id uuid NOT NULL REFERENCES platform_agent.action_offers(id) ON DELETE RESTRICT,
    invocation_id uuid,
    operation text NOT NULL CHECK (operation IN ('conversation_action.offered','conversation_action.confirmed')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (offer_id,operation),
    FOREIGN KEY (invocation_id,offer_id) REFERENCES platform_agent.action_confirmations(id,offer_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'offer_id')::uuid=offer_id
        AND (payload->>'invocation_id')::uuid IS NOT DISTINCT FROM invocation_id
        AND payload->>'operation'=operation AND (payload->>'actor_id')::uuid=actor_id
        AND ((operation='conversation_action.offered' AND invocation_id IS NULL)
            OR (operation='conversation_action.confirmed' AND invocation_id IS NOT NULL))) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.action_offer_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id
        WHERE head.id=NEW.conversation_id AND head.status='active' AND head.owner_id=NEW.owner_id
        AND head.revision=NEW.conversation_revision AND head.agent_version_id=NEW.agent_version_id
        AND head.agent_hash=NEW.agent_hash AND turn.id=NEW.turn_id AND turn.status='completed'
        AND turn.owner_id=NEW.owner_id AND turn.agent_version_id=NEW.agent_version_id
        AND response.id=NEW.response_id AND response.integrity_hash=NEW.response_hash
        AND response.payload->'decision'->>'outcome' IN ('single_match','ambiguous')
        AND response.payload->'decision'->'requires_confirmation'='true'::jsonb
        AND EXISTS (SELECT 1 FROM jsonb_array_elements(response.payload->'decision'->'choices') choice
            WHERE choice->>'kind'='Action' AND choice->'reference'=NEW.payload->'capability')) THEN
        RAISE EXCEPTION 'conversation Action offer source mismatch' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_agent.version_capabilities selected
        JOIN platform_agent.versions version ON version.id=selected.version_id
        JOIN platform_publication.publications publication ON publication.id=selected.publication_id
        JOIN platform_publication.candidates candidate ON candidate.id=publication.candidate_id
        JOIN platform_runtime.deployments deployment ON deployment.id=NEW.deployment_id
        WHERE selected.version_id=NEW.agent_version_id AND version.hash=NEW.agent_hash
        AND selected.publication_id=NEW.publication_id AND selected.payload=NEW.payload->'capability'
        AND candidate.id=(NEW.payload->'capability'->>'candidate_id')::uuid
        AND candidate.digest=NEW.payload->'capability'->>'digest'
        AND candidate.business_id=(NEW.payload->'capability'->>'business_id')::uuid
        AND candidate.business_version_id=(NEW.payload->'capability'->>'business_version_id')::uuid
        AND candidate.payload->>'business_hash'=NEW.payload->'capability'->>'business_hash'
        AND candidate.payload->'declaration'->>'kind'='Action'
        AND candidate.payload->'declaration'->>'version'=NEW.payload->'capability'->>'capability_version'
        AND candidate.payload->'mapping'->>'operation'='start'
        AND deployment.business_id=candidate.business_id AND deployment.version_id=candidate.business_version_id
        AND deployment.snapshot_hash=candidate.payload->>'business_hash'
        AND deployment.environment='TEST' AND deployment.definition_id IS NOT NULL
        AND deployment.engine_deployment_id IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM jsonb_object_keys(NEW.payload->'request'->'fields') field
            WHERE NOT candidate.payload->'declaration'->'input_fields' ? field)) THEN
        RAISE EXCEPTION 'conversation Action offer target mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.action_confirmation_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_offers offer
        JOIN platform_conversation.heads head ON head.id=offer.conversation_id
        WHERE offer.id=NEW.offer_id AND offer.integrity_hash=NEW.offer_hash
        AND offer.conversation_id=NEW.conversation_id AND offer.turn_id=NEW.turn_id
        AND offer.owner_id=NEW.owner_id AND head.status='active' AND head.owner_id=NEW.owner_id
        AND head.revision=offer.conversation_revision
        AND (NEW.payload->'request'->>'expected_conversation_revision')::bigint=offer.conversation_revision
        AND NEW.payload->'capability'=offer.payload->'capability'
        AND NEW.payload->>'agent_version_id'=offer.payload->>'agent_version_id'
        AND NEW.payload->>'agent_hash'=offer.payload->>'agent_hash') THEN
        RAISE EXCEPTION 'conversation Action confirmation source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.action_confirmation_event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_offers WHERE id=NEW.offer_id AND owner_id=NEW.actor_id)
        OR (NEW.operation='conversation_action.offered' AND NOT EXISTS (
            SELECT 1 FROM platform_agent.action_offers WHERE id=NEW.offer_id
            AND payload->>'trace_id'=NEW.payload->>'trace_id'))
        OR (NEW.operation='conversation_action.confirmed' AND NOT EXISTS (
            SELECT 1 FROM platform_agent.action_confirmations WHERE id=NEW.invocation_id
            AND offer_id=NEW.offer_id AND owner_id=NEW.actor_id
            AND payload->>'trace_id'=NEW.payload->>'trace_id')) THEN
        RAISE EXCEPTION 'conversation Action event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER action_offer_source BEFORE INSERT ON platform_agent.action_offers
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_offer_source_guard();
CREATE OR REPLACE TRIGGER action_offer_change BEFORE UPDATE OR DELETE ON platform_agent.action_offers
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_offer_truncate BEFORE TRUNCATE ON platform_agent.action_offers
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_confirmation_source BEFORE INSERT ON platform_agent.action_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_confirmation_source_guard();
CREATE OR REPLACE TRIGGER action_confirmation_change BEFORE UPDATE OR DELETE ON platform_agent.action_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_confirmation_truncate BEFORE TRUNCATE ON platform_agent.action_confirmations
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_confirmation_event_source BEFORE INSERT ON platform_agent.action_confirmation_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_confirmation_event_guard();
CREATE OR REPLACE TRIGGER action_confirmation_event_change BEFORE UPDATE OR DELETE ON platform_agent.action_confirmation_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_confirmation_event_truncate BEFORE TRUNCATE ON platform_agent.action_confirmation_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
