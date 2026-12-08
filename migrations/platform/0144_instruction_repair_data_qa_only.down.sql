-- Refuses while an instruction repair of a 问数-only agent (no capabilities) exists: the evidence is
-- append-only and the original check would reject it.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.instruction_repairs
               WHERE jsonb_array_length(payload->'capabilities') = 0) THEN
        RAISE EXCEPTION 'instruction repairs without capabilities exist';
    END IF;
END $$;
ALTER TABLE platform_agent.instruction_repairs DROP CONSTRAINT IF EXISTS instruction_repairs_check;
ALTER TABLE platform_agent.instruction_repairs ADD CONSTRAINT instruction_repairs_check
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND payload->>'run_hash'=run_hash
        AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND payload->>'idempotency_key'=key AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
        AND jsonb_array_length(payload->'capabilities') BETWEEN 1 AND 100
        AND jsonb_typeof(payload->'model')='object'
        AND char_length(payload->>'current_instruction')<=16000) IS TRUE);
