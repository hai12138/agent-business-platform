-- A-2: enterprise Action offers (agent_session source only) share the offer table.
DO $$
DECLARE names text[];
BEGIN
    SELECT array_agg(c.conname::text) INTO names FROM pg_constraint c
        WHERE c.conrelid='platform_agent.action_offers'::regclass AND c.contype='c'
        AND (SELECT attnum FROM pg_attribute WHERE attrelid=c.conrelid
            AND attname='payload' AND NOT attisdropped)=ANY(c.conkey);
    IF cardinality(names) IS DISTINCT FROM 1 OR names[1]<>'action_offer_payload' THEN
        RAISE EXCEPTION 'unexpected Conversation Action offer contract' USING ERRCODE='23514';
    END IF;
END; $$;
ALTER TABLE platform_agent.action_offers DROP CONSTRAINT action_offer_payload;
ALTER TABLE platform_agent.action_offers ADD CONSTRAINT action_offer_payload
    CHECK ((((((payload ->> 'id'::text))::uuid = id) AND (((payload ->> 'conversation_id'::text))::uuid = conversation_id) AND (((payload ->> 'conversation_revision'::text))::bigint = conversation_revision) AND (((payload ->> 'turn_id'::text))::uuid = turn_id) AND (NOT (((payload ->> 'response_id'::text))::uuid IS DISTINCT FROM response_id)) AND (NOT ((payload ->> 'response_hash'::text) IS DISTINCT FROM response_hash)) AND (((payload ->> 'owner_id'::text))::uuid = owner_id) AND (((payload ->> 'agent_version_id'::text))::uuid = agent_version_id) AND ((payload ->> 'agent_hash'::text) = agent_hash) AND ((((payload -> 'capability'::text) ->> 'publication_id'::text))::uuid = publication_id) AND ((((payload -> 'request'::text) ->> 'publication_id'::text))::uuid = publication_id) AND ((((payload -> 'request'::text) ->> 'expected_conversation_revision'::text))::bigint = conversation_revision) AND ((((((payload -> 'request'::text) -> 'target'::text) ->> 'kind'::text) = 'start'::text) AND (task_id IS NULL) AND (((((payload -> 'request'::text) -> 'target'::text) ->> 'deployment_id'::text))::uuid = deployment_id)) OR (((((payload -> 'request'::text) -> 'target'::text) ->> 'kind'::text) = 'task_action'::text) AND (task_id IS NOT NULL) AND (((((payload -> 'request'::text) -> 'target'::text) ->> 'task_id'::text))::uuid = task_id) AND ((((payload -> 'request'::text) ->> 'expected_task_revision'::text))::bigint > 0)) OR (((((payload -> 'request'::text) -> 'target'::text) ->> 'kind'::text) = 'enterprise_action'::text) AND (task_id IS NULL))) AND (jsonb_typeof(((payload -> 'request'::text) -> 'fields'::text)) = 'object'::text) AND (((payload -> 'request'::text) ->> 'idempotency_key'::text) = key) AND ((payload ->> 'integrity_hash'::text) = integrity_hash) AND ((payload ->> 'projection_hash'::text) ~ '^[a-f0-9]{64}$'::text) AND ((payload ->> 'request_hash'::text) ~ '^[a-f0-9]{64}$'::text)) IS TRUE));
CREATE OR REPLACE FUNCTION platform_agent.enterprise_action_offer_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.source_kind<>'agent_session' OR NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.session_tool_calls tool ON tool.turn_id=turn.id
        JOIN platform_conversation.session_runs run ON run.id=tool.run_id
        JOIN platform_conversation.session_run_endings ending ON ending.run_id=run.id
        WHERE head.id=NEW.conversation_id AND head.status='active' AND head.owner_id=NEW.owner_id
        AND head.revision=NEW.conversation_revision AND head.agent_version_id=NEW.agent_version_id
        AND head.agent_hash=NEW.agent_hash AND turn.id=NEW.turn_id AND turn.status='completed'
        AND turn.owner_id=NEW.owner_id AND turn.agent_version_id=NEW.agent_version_id
        AND tool.id=NEW.tool_call_id AND tool.conversation_id=NEW.conversation_id
        AND tool.owner_id=NEW.owner_id AND tool.kind='Action'
        AND tool.publication_id=NEW.publication_id
        AND tool.payload->'capability'=NEW.payload->'capability'
        AND ending.status='completed'
        AND tool.target_id IS NULL AND NEW.task_id IS NULL) THEN
        RAISE EXCEPTION 'conversation enterprise Action offer session source mismatch' USING ERRCODE='23514';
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
        AND candidate.payload->'mapping'->>'operation'='enterprise_action'
        AND deployment.business_id=candidate.business_id AND deployment.version_id=candidate.business_version_id
        AND deployment.snapshot_hash=candidate.payload->>'business_hash'
        AND deployment.environment='TEST' AND deployment.definition_id IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM jsonb_object_keys(NEW.payload->'request'->'fields') field
            WHERE NOT candidate.payload->'declaration'->'input_fields' ? field)) THEN
        RAISE EXCEPTION 'conversation enterprise Action offer target mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER enterprise_action_offer_source BEFORE INSERT ON platform_agent.action_offers
FOR EACH ROW WHEN (NEW.payload->'request'->'target'->>'kind'='enterprise_action')
EXECUTE FUNCTION platform_agent.enterprise_action_offer_source_guard();
