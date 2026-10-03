-- Approved A2 exact target admission; existing rows/hashes and all other checks unchanged.
-- Retained Linux facts make validation fail atomically; never delete or relabel them.
ALTER TABLE platform_agent.runtime_action_test_deliveries
    DROP CONSTRAINT runtime_action_test_deliveries_check,
    ADD CONSTRAINT runtime_action_test_deliveries_check CHECK (((payload->>'claim_id')::uuid=claim_id AND (payload->>'attempt_id')::uuid=attempt_id
        AND payload->>'confirmation_hash'=confirmation_hash
        AND (payload->>'invocation_id')::uuid=invocation_id AND payload->>'invocation_hash'=invocation_hash
        AND (payload->>'execution_link_id')::uuid=execution_link_id
        AND payload->>'execution_link_hash'=execution_link_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'gateway_version'='1.1.0'
        AND payload->>'gateway_payload_sha256'='fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05'
        AND payload->>'gateway_result_hash' ~ '^[a-f0-9]{64}$'
        AND payload->>'receipt_hash' ~ '^[a-f0-9]{64}$'
        AND payload->'receipt'->>'contract'='platform-agent-invocation/1'
        AND payload->'receipt'->>'mode'='action'
        AND (payload->'receipt'->>'invocation_ref')::uuid=invocation_id
        AND (payload->'receipt'->>'trace_id')::uuid=trace_id
        AND (payload->'receipt'->>'result_ref')::uuid=execution_link_id
        AND payload->'receipt'->'result'->>'kind'='action'
        AND (payload->'receipt'->'result'->>'command_ref')::uuid=command_id
        AND payload->'receipt'->'result'->>'state' IN
            ('pending','dispatching','succeeded','failed','outcome_unknown')) IS TRUE);
