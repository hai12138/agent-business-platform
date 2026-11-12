-- Disposable fixture only: rows using agent sessions block this down.
ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation','agent_instruction_repair','routing_failure_diagnosis'));
DO $downgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.invocation_source_guard()',
$a1$    IF NEW.source_kind='agent_session' THEN
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.session_tool_calls tool
            JOIN platform_conversation.session_runs run ON run.id=tool.run_id
            JOIN platform_conversation.turns turn ON turn.id=run.turn_id
            JOIN platform_agent.versions version ON version.id=turn.agent_version_id
            WHERE tool.id=NEW.tool_call_id AND tool.turn_id=NEW.turn_id
            AND tool.conversation_id=NEW.conversation_id AND tool.owner_id=NEW.owner_id
            AND turn.status='routing' AND turn.agent_version_id=NEW.agent_version_id
            AND turn.agent_hash=NEW.agent_hash AND version.hash=NEW.agent_hash
            AND tool.kind='Query' AND tool.publication_id=NEW.publication_id
            AND tool.payload->'capability'=NEW.payload->'capability') THEN
            RAISE EXCEPTION 'invocation session source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_conversation.assistant_responses response
        JOIN platform_conversation.turns turn ON turn.id=response.turn_id$a1$,
$b1$    IF NOT EXISTS (SELECT 1 FROM platform_conversation.assistant_responses response
        JOIN platform_conversation.turns turn ON turn.id=response.turn_id$b1$),
    (2, 'platform_provider_execution.source_guard()',
$a2$        agent := COALESCE(configuration->>'execution_profile','') IN ('agent-intent-classification/1','agent-session/1');$a2$,
$b2$        agent := configuration->>'execution_profile' IS NOT DISTINCT FROM 'agent-intent-classification/1';$b2$),
    (3, 'platform_provider_execution.source_guard()',
$a3$            OR configuration->>'allowed_context' IS DISTINCT FROM CASE WHEN configuration->>'execution_profile'='agent-session/1'
                THEN 'agent-session-context/1' ELSE 'agent-context/1' END) THEN$a3$,
$b3$            OR configuration->>'allowed_context' IS DISTINCT FROM 'agent-context/1') THEN$b3$),
    (4, 'platform_provider_execution.source_guard()',
$a4$    IF (NEW.source='agent_session_step') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'agent-session/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$a4$,
$b4$    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$b4$),
    (5, 'platform_provider_execution.source_guard()',
$a5$(NEW.source IN ('agent_intent','agent_session_step') AND EXISTS ($a5$,
$b5$(NEW.source='agent_intent' AND EXISTS ($b5$),
    (6, 'platform_provider_execution.source_guard()',
$a6$    ELSIF NEW.source='agent_session_step' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_conversation.session_steps s
            JOIN platform_conversation.session_runs r ON r.id=s.run_id
            JOIN platform_conversation.turns t ON t.id=r.turn_id AND t.revision=r.turn_revision
            JOIN platform_agent.versions v ON v.id=r.agent_version_id
            WHERE s.id=NEW.source_id AND t.status='routing' AND r.owner_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_conversation.session_run_endings x WHERE x.run_id=r.id)
            AND v.payload->'configuration'->'model_policy'=jsonb_build_object(
                'resource_id',a.policy_id::text,'version',a.policy_revision::text)) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='agent_intent' THEN$a6$,
$b6$    ELSIF NEW.source='agent_intent' THEN$b6$),
    (7, 'platform_provider_execution.source_guard()',
$a7$configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1','failure-diagnosis-context/1','agent-session-context/1')$a7$,
$b7$configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1','failure-diagnosis-context/1')$b7$)
    ) AS t(n, fn, after, before) ORDER BY n DESC LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF r.n = 5 AND strpos(source, r.after) = 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.after, ''))) / length(r.after);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'agent session guard downgrade prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.after, r.before);
    END LOOP;
END $downgrade$;
ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS invocations_check;
ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS invocations_source_exactly_one;
ALTER TABLE platform_agent.invocations ADD CONSTRAINT invocations_check
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'response_id')::uuid=response_id
        AND payload->>'response_hash'=response_hash AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
        AND (payload->'capability'->>'publication_id')::uuid=publication_id
        AND (payload->'capability'->>'candidate_id')::uuid=candidate_id
        AND payload->'capability'->>'digest'=digest
        AND (payload->'capability'->>'business_id')::uuid=business_id
        AND (payload->'capability'->>'business_version_id')::uuid=business_version_id
        AND payload->'capability'->>'business_hash'=business_hash
        AND (payload->'capability'->>'capability_id')::uuid=capability_id
        AND payload->'capability'->>'capability_version'=capability_version
        AND payload->>'mode'=mode AND payload->'request'->>'idempotency_key'=key
        AND (payload->'request'->>'publication_id')::uuid=publication_id
        AND payload->>'request_hash'=request_hash AND (payload->>'execution_id')::uuid=execution_id
        AND (payload->>'request_id')::uuid=request_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE);
ALTER TABLE platform_agent.invocations ALTER COLUMN response_id SET NOT NULL;
ALTER TABLE platform_agent.invocations ALTER COLUMN response_hash SET NOT NULL;
ALTER TABLE platform_agent.invocations DROP COLUMN IF EXISTS tool_call_id;
ALTER TABLE platform_agent.invocations DROP COLUMN IF EXISTS source_kind;
CREATE OR REPLACE FUNCTION platform_conversation.routing_turn_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IN ('routing','completed','failed')
        OR (TG_OP='UPDATE' AND OLD.status='routing' AND NEW.status='cancelled') THEN
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.routing_claims WHERE turn_id=NEW.id) THEN
            RAISE EXCEPTION 'durable routing claim required' USING ERRCODE='23514';
        END IF;
    END IF;
    IF NEW.status='completed' AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.assistant_responses
        WHERE turn_id=NEW.id AND turn_revision=NEW.revision
    ) THEN
        RAISE EXCEPTION 'completed routing response required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TABLE IF EXISTS platform_conversation.session_messages;
DROP TABLE IF EXISTS platform_conversation.session_tool_results;
DROP TABLE IF EXISTS platform_conversation.session_tool_calls;
DROP TABLE IF EXISTS platform_conversation.session_steps;
DROP TABLE IF EXISTS platform_conversation.session_run_endings;
DROP TABLE IF EXISTS platform_conversation.session_runs;
DROP FUNCTION IF EXISTS platform_conversation.session_message_guard();
DROP FUNCTION IF EXISTS platform_conversation.session_next_seq(uuid);
DROP FUNCTION IF EXISTS platform_conversation.session_tool_result_guard();
DROP FUNCTION IF EXISTS platform_conversation.session_tool_call_guard();
DROP FUNCTION IF EXISTS platform_conversation.session_step_guard();
DROP FUNCTION IF EXISTS platform_conversation.session_run_ending_guard();
DROP FUNCTION IF EXISTS platform_conversation.session_run_guard();
