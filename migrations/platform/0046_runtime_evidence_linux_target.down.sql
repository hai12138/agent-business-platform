-- Approved A2 exact target admission; existing rows/hashes and all other checks unchanged.
-- Retained Linux facts make validation fail atomically; never delete or relabel them.
ALTER TABLE platform_agent.runtime_test_results
    DROP CONSTRAINT runtime_test_results_check,
    ADD CONSTRAINT runtime_test_results_check CHECK (((payload->>'id')::uuid=id AND (payload->>'claim_id')::uuid=claim_id
        AND payload->>'claim_hash'=claim_hash AND (payload->>'attempt_id')::uuid=attempt_id
        AND (payload->>'conversation_id')::uuid=conversation_id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'response_id')::uuid=response_id AND payload->>'response_hash'=response_hash
        AND (payload->>'invocation_id')::uuid=invocation_id AND payload->>'invocation_hash'=invocation_hash
        AND (payload->>'execution_id')::uuid=execution_id AND (payload->>'receipt_ref')::uuid=receipt_ref
        AND payload->>'receipt_hash'=receipt_hash AND payload->>'model_evidence_hash'=model_evidence_hash
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'state'='passed' AND payload->>'gateway_version'='1.1.0'
        AND payload->>'gateway_payload_sha256'='fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05'
        AND payload->>'gateway_result_hash' ~ '^[a-f0-9]{64}$'
        AND payload->'coverage'->>'kind'='selected_query'
        AND payload->'coverage'->>'channel' IN ('web','h5')
        AND jsonb_typeof(payload->'coverage'->'capability')='object') IS TRUE);
