-- Apply explicitly in one transaction; do not remove retained claims to enable rollback.
LOCK TABLE platform_agent.runtime_test_claims IN SHARE ROW EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM platform_agent.runtime_test_claims claim
        JOIN platform_agent.versions agent ON agent.id=claim.agent_version_id
        WHERE agent.payload->'configuration'->'extra_knowledge' IS DISTINCT FROM '[]'::jsonb
    ) THEN
        RAISE EXCEPTION 'retained knowledge runtime claim blocks down' USING ERRCODE='23514';
    END IF;
END; $$;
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
