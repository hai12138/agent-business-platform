-- Disposable fixture only. Operational rollback retains 问数 agent test evidence.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.runtime_availability WHERE dataqa_evidence_id IS NOT NULL OR claim_id IS NULL)
       OR EXISTS (SELECT 1 FROM platform_dataqa.agent_test_evidence) THEN
        RAISE EXCEPTION '问数 agent test evidence retained';
    END IF;
END $downgrade$;
DO $guard$
DECLARE source text;
BEGIN
    source := pg_get_functiondef('platform_agent.availability_source_guard()'::regprocedure);
    source := regexp_replace(source, E'    IF NEW.dataqa_evidence_id IS NOT NULL AND NOT EXISTS \\(.*?    IF NEW.claim_id IS NULL THEN\\s+RETURN NEW;\\s+END IF;\\n', '', 's');
    EXECUTE source;
END $guard$;
ALTER TABLE platform_agent.runtime_availability DROP CONSTRAINT availability_payload_check;
ALTER TABLE platform_agent.runtime_availability_revisions DROP CONSTRAINT availability_revision_payload_check;
ALTER TABLE platform_agent.runtime_availability DROP COLUMN dataqa_evidence_id;
ALTER TABLE platform_agent.runtime_availability
    ALTER COLUMN claim_id SET NOT NULL, ALTER COLUMN claim_hash SET NOT NULL,
    ALTER COLUMN result_id SET NOT NULL, ALTER COLUMN result_hash SET NOT NULL,
    ALTER COLUMN model_evidence_hash SET NOT NULL;
ALTER TABLE platform_agent.runtime_availability_revisions
    ALTER COLUMN claim_id SET NOT NULL, ALTER COLUMN result_id SET NOT NULL;
ALTER TABLE platform_agent.runtime_availability ADD CONSTRAINT availability_payload_check CHECK (((payload->>'configuration_id')::uuid=configuration_id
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
    AND jsonb_array_length(payload->'capabilities')>0) IS TRUE);
ALTER TABLE platform_agent.runtime_availability_revisions ADD CONSTRAINT availability_revision_payload_check CHECK (((payload->>'configuration_id')::uuid=configuration_id
    AND (payload->>'revision')::bigint=revision
    AND (payload->>'configuration_revision')::bigint=configuration_revision
    AND (payload->>'claim_id')::uuid=claim_id AND (payload->>'result_id')::uuid=result_id
    AND (payload->>'actor_id')::uuid=actor_id AND payload->>'integrity_hash'=integrity_hash) IS TRUE);
DROP TABLE platform_dataqa.agent_test_evidence;
