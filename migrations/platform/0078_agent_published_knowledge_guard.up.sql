-- CR-WORKORDER-AGENT-REPLY-001 D: bounded exact references, not knowledge authorization.
-- Apply explicitly in one transaction. No retained rows, hashes, grants or engine tables change.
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
        OR (CASE
            WHEN jsonb_typeof(version->'configuration'->'extra_knowledge')
                IS DISTINCT FROM 'array' THEN true
            WHEN jsonb_array_length(version->'configuration'->'extra_knowledge')>100 THEN true
            ELSE EXISTS (
                SELECT 1 FROM jsonb_array_elements(
                    version->'configuration'->'extra_knowledge') AS knowledge_refs(reference)
                WHERE CASE WHEN jsonb_typeof(reference) IS DISTINCT FROM 'object' THEN true
                    ELSE (reference - ARRAY['resource_id','version']) IS DISTINCT FROM '{}'::jsonb
                        OR jsonb_typeof(reference->'resource_id') IS DISTINCT FROM 'string'
                        OR jsonb_typeof(reference->'version') IS DISTINCT FROM 'string'
                        OR (reference->>'resource_id' ~
                            '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
                            IS NOT TRUE
                        OR (reference->>'version' ~ '^[1-9][0-9]{0,8}$') IS NOT TRUE
                    END)
                OR jsonb_array_length(version->'configuration'->'extra_knowledge')<>(
                    SELECT count(DISTINCT reference) FROM jsonb_array_elements(
                        version->'configuration'->'extra_knowledge') AS knowledge_refs(reference))
            END) THEN
        RAISE EXCEPTION 'runtime test claim source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT COALESCE(jsonb_agg(payload ORDER BY position),'[]'::jsonb) INTO capabilities
    FROM platform_agent.version_capabilities WHERE version_id=NEW.agent_version_id;
    IF capabilities IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'runtime test capability set mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
