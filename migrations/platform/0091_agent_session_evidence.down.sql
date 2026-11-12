-- Disposable fixture only: session-sourced evidence or evaluation rows block this down.
DO $downgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.runtime_test_result_guard()',
$b1$    IF NEW.source_kind='agent_session' THEN
        IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_dispatches dispatch
            JOIN platform_agent.runtime_test_attempts attempt ON attempt.id=dispatch.attempt_id
            JOIN platform_agent.runtime_test_claims claim ON claim.id=dispatch.claim_id
            JOIN platform_agent.runtime_configurations config ON config.id=claim.configuration_id
            JOIN platform_agent.invocations invocation ON invocation.id=dispatch.invocation_id
            JOIN platform_conversation.session_tool_calls tool ON tool.id=invocation.tool_call_id
            JOIN platform_conversation.session_run_endings ending ON ending.run_id=tool.run_id
            JOIN platform_agent.query_receipts receipt ON receipt.invocation_id=invocation.id
            WHERE dispatch.claim_id=NEW.claim_id AND dispatch.attempt_id=NEW.attempt_id
            AND dispatch.invocation_id=NEW.invocation_id AND dispatch.invocation_hash=NEW.invocation_hash
            AND claim.integrity_hash=NEW.claim_hash AND claim.model_evidence_hash=NEW.model_evidence_hash
            AND config.revision=claim.configuration_revision AND config.digest=claim.configuration_digest
            AND attempt.conversation_id=NEW.conversation_id AND attempt.turn_id=NEW.turn_id
            AND tool.id=NEW.tool_call_id AND tool.turn_id=attempt.turn_id AND tool.kind='Query'
            AND ending.status='completed'
            AND invocation.integrity_hash=NEW.invocation_hash
            AND invocation.execution_id=NEW.execution_id AND invocation.trace_id=NEW.trace_id
            AND receipt.result_ref=NEW.receipt_ref AND receipt.integrity_hash=NEW.receipt_hash
            AND receipt.payload->>'mode'='query' AND receipt.payload->'result'->>'kind'='query'
            AND NEW.payload->'coverage'->'capability'=invocation.payload->'capability'
            AND NEW.payload->'coverage'->>'channel'=claim.payload->>'channel'
            AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
            AND NEW.created_at>=dispatch.created_at) THEN
            RAISE EXCEPTION 'runtime test result session source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_dispatches dispatch$b1$,
$a1$    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_dispatches dispatch$a1$),
    (2, 'platform_agent.runtime_test_dispatch_guard()',
$b2$    IF EXISTS (SELECT 1 FROM platform_agent.invocations WHERE id=NEW.invocation_id AND tool_call_id IS NOT NULL) THEN
        IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_attempts attempt
            JOIN platform_agent.runtime_test_claims claim ON claim.id=attempt.claim_id
            JOIN platform_agent.runtime_configurations config ON config.id=claim.configuration_id
            JOIN platform_agent.invocations invocation ON invocation.id=NEW.invocation_id
            JOIN platform_conversation.session_tool_calls tool ON tool.id=invocation.tool_call_id
            WHERE attempt.id=NEW.attempt_id AND attempt.claim_id=NEW.claim_id
            AND config.revision=claim.configuration_revision AND config.digest=claim.configuration_digest
            AND invocation.integrity_hash=NEW.invocation_hash AND invocation.mode='query'
            AND invocation.conversation_id=attempt.conversation_id AND invocation.turn_id=attempt.turn_id
            AND invocation.owner_id=claim.actor_id AND invocation.agent_version_id=claim.agent_version_id
            AND invocation.agent_hash=claim.agent_hash AND invocation.trace_id=claim.trace_id
            AND tool.turn_id=attempt.turn_id AND tool.kind='Query'
            AND claim.payload->'capabilities' @> jsonb_build_array(invocation.payload->'capability')
            AND claim.actor_id=NEW.actor_id AND claim.trace_id=NEW.trace_id
            AND NEW.created_at>=invocation.created_at) THEN
            RAISE EXCEPTION 'runtime test dispatch session source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_attempts attempt
        JOIN platform_agent.runtime_test_claims claim ON claim.id=attempt.claim_id$b2$,
$a2$    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_attempts attempt
        JOIN platform_agent.runtime_test_claims claim ON claim.id=attempt.claim_id$a2$),
    (3, 'platform_agent.routing_evaluation_result_guard()',
$b3$    IF NEW.tool_call_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.session_tool_calls tool
        WHERE tool.id=NEW.tool_call_id AND tool.turn_id=NEW.turn_id
        AND tool.conversation_id=NEW.conversation_id AND tool.owner_id=run.actor_id) THEN
        RAISE EXCEPTION 'routing evaluation tool call mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.follow_up_tool_call_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.session_tool_calls tool
        WHERE tool.id=NEW.follow_up_tool_call_id AND tool.turn_id=NEW.follow_up_turn_id
        AND tool.conversation_id=NEW.conversation_id AND tool.owner_id=run.actor_id) THEN
        RAISE EXCEPTION 'routing evaluation follow-up tool call mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.verdict<>'error' AND NEW.response_id IS NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.session_runs session
        JOIN platform_conversation.session_run_endings ending ON ending.run_id=session.id
        WHERE session.turn_id=NEW.turn_id AND session.conversation_id=NEW.conversation_id
        AND session.owner_id=run.actor_id AND ending.status='completed'
        AND EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_conversations link
            WHERE link.conversation_id=NEW.conversation_id AND link.run_id=NEW.run_id
            AND link.case_index=NEW.case_index)) THEN
        RAISE EXCEPTION 'routing evaluation session turn required' USING ERRCODE='23514';
    END IF;
    IF NEW.follow_up_turn_id IS NOT NULL AND NEW.follow_up_response_id IS NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.session_runs session
        JOIN platform_conversation.session_run_endings ending ON ending.run_id=session.id
        WHERE session.turn_id=NEW.follow_up_turn_id AND session.owner_id=run.actor_id
        AND ending.status='completed') THEN
        RAISE EXCEPTION 'routing evaluation follow-up session turn required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $function$$b3$,
$a3$    RETURN NEW;
END; $function$$a3$),
    (4, 'platform_agent.availability_source_guard()',
$b4$AND result.response_id IS NOT DISTINCT FROM invocation.response_id
            AND result.response_hash IS NOT DISTINCT FROM invocation.response_hash$b4$,
$a4$AND result.response_id=invocation.response_id
            AND result.response_hash=invocation.response_hash$a4$)
    ) AS t(n, fn, after, before) ORDER BY n DESC LOOP
        IF r.n = 4 AND to_regprocedure(r.fn) IS NULL THEN CONTINUE; END IF;
        source := pg_get_functiondef(r.fn::regprocedure);
        hits := (length(source) - length(replace(source, r.after, ''))) / length(r.after);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'agent session evidence guard downgrade prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.after, r.before);
    END LOOP;
END $downgrade$;
ALTER TABLE platform_agent.routing_evaluation_results DROP CONSTRAINT routing_evaluation_results_follow_up_check;
ALTER TABLE platform_agent.routing_evaluation_results ADD CONSTRAINT routing_evaluation_results_follow_up_check CHECK (
    ((verdict <> 'passed_after_follow_up') OR (follow_up_response_id IS NOT NULL))
    AND ((follow_up_turn_id IS NULL) = (follow_up_response_id IS NULL))
    AND ((follow_up_response_id IS NULL) = (follow_up_response_hash IS NULL)));
ALTER TABLE platform_agent.routing_evaluation_results DROP CONSTRAINT routing_evaluation_results_check1;
ALTER TABLE platform_agent.routing_evaluation_results ADD CONSTRAINT routing_evaluation_results_check1 CHECK (
    (verdict = 'error') OR ((response_id IS NOT NULL) AND (turn_id IS NOT NULL) AND (conversation_id IS NOT NULL)
    AND (response_hash IS NOT NULL)
    AND ((payload ->> 'outcome') = ANY (ARRAY['single_match','ambiguous','no_match','clarification_required']))));
ALTER TABLE platform_agent.routing_evaluation_results DROP COLUMN IF EXISTS follow_up_tool_call_id;
ALTER TABLE platform_agent.routing_evaluation_results DROP COLUMN IF EXISTS tool_call_id;
DROP TABLE IF EXISTS platform_agent.routing_evaluation_conversations;
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_conversation_guard();
DO $payload$
DECLARE definition text; tightened text;
BEGIN
    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
        WHERE conrelid='platform_agent.runtime_test_results'::regclass AND conname='runtime_test_results_check';
    tightened := replace(replace(definition,
        '(NOT (((payload ->> ''response_id''::text))::uuid IS DISTINCT FROM response_id))',
        '(((payload ->> ''response_id''::text))::uuid = response_id)'),
        '(NOT ((payload ->> ''response_hash''::text) IS DISTINCT FROM response_hash))',
        '((payload ->> ''response_hash''::text) = response_hash)');
    ALTER TABLE platform_agent.runtime_test_results DROP CONSTRAINT runtime_test_results_check;
    EXECUTE 'ALTER TABLE platform_agent.runtime_test_results ADD CONSTRAINT runtime_test_results_check ' || tightened;
END $payload$;
ALTER TABLE platform_agent.runtime_test_results DROP CONSTRAINT IF EXISTS runtime_test_results_source_exactly_one;
ALTER TABLE platform_agent.runtime_test_results ALTER COLUMN response_id SET NOT NULL;
ALTER TABLE platform_agent.runtime_test_results ALTER COLUMN response_hash SET NOT NULL;
ALTER TABLE platform_agent.runtime_test_results DROP COLUMN IF EXISTS tool_call_id;
ALTER TABLE platform_agent.runtime_test_results DROP COLUMN IF EXISTS source_kind;
