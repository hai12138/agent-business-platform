-- A version that assembles only knowledge has no capability test and no data-QA evidence to cite:
-- its availability row carries neither (CR-EXTERNAL-VISITOR §6).
ALTER TABLE platform_agent.runtime_availability DROP CONSTRAINT availability_payload_check;
ALTER TABLE platform_agent.runtime_availability ADD CONSTRAINT availability_payload_check CHECK (((payload->>'configuration_id')::uuid=configuration_id
    AND (payload->>'configuration_revision')::bigint=configuration_revision
    AND payload->>'configuration_digest'=configuration_digest
    AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
    AND payload->>'agent_hash'=agent_hash
    AND (payload->>'claim_id')::uuid IS NOT DISTINCT FROM claim_id
    AND payload->>'claim_hash' IS NOT DISTINCT FROM claim_hash
    AND (payload->>'result_id')::uuid IS NOT DISTINCT FROM result_id
    AND payload->>'result_hash' IS NOT DISTINCT FROM result_hash
    AND payload->>'model_evidence_hash' IS NOT DISTINCT FROM model_evidence_hash
    AND (payload->>'dataqa_evidence_id')::uuid IS NOT DISTINCT FROM dataqa_evidence_id
    AND (payload->>'enabled')::boolean=enabled AND (payload->>'revision')::bigint=revision
    AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
    AND (payload->>'changed_at')::timestamptz=changed_at
    AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
    AND jsonb_typeof(payload->'capabilities')='array'
    AND ((claim_id IS NOT NULL AND result_id IS NOT NULL
          AND claim_hash IS NOT NULL AND result_hash IS NOT NULL AND model_evidence_hash IS NOT NULL)
         OR (dataqa_evidence_id IS NOT NULL AND claim_id IS NULL AND result_id IS NULL
             AND jsonb_array_length(payload->'capabilities')=0)
         OR (dataqa_evidence_id IS NULL AND claim_id IS NULL AND result_id IS NULL
             AND claim_hash IS NULL AND result_hash IS NULL AND model_evidence_hash IS NULL
             AND payload->>'knowledge_only'='true'
             AND jsonb_array_length(payload->'capabilities')=0))) IS TRUE);
