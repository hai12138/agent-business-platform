-- Disposable fixture only: rows using passed_after_follow_up, overrides or chat turns block this down.
DROP TABLE IF EXISTS platform_agent.routing_evaluation_chat_turns;
DROP TABLE IF EXISTS platform_agent.routing_evaluation_overrides;
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_chat_turn_event_complete();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_override_event_complete();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_chat_turn_guard();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_override_guard();
ALTER TABLE platform_agent.routing_evaluation_outbox DISABLE TRIGGER routing_evaluation_event_change;
DELETE FROM platform_agent.routing_evaluation_outbox WHERE operation IN
    ('runtime.routing_evaluation_override_recorded','runtime.routing_evaluation_chat_turn_added');
ALTER TABLE platform_agent.routing_evaluation_outbox ENABLE TRIGGER routing_evaluation_event_change;
ALTER TABLE platform_agent.routing_evaluation_results DISABLE TRIGGER routing_evaluation_result_change;
DELETE FROM platform_agent.routing_evaluation_results WHERE verdict='passed_after_follow_up';
ALTER TABLE platform_agent.routing_evaluation_results ENABLE TRIGGER routing_evaluation_result_change;
DROP INDEX IF EXISTS platform_agent.routing_evaluation_outbox_once;
ALTER TABLE platform_agent.routing_evaluation_outbox DROP CONSTRAINT IF EXISTS routing_evaluation_outbox_operation_check;
ALTER TABLE platform_agent.routing_evaluation_outbox ADD CONSTRAINT routing_evaluation_outbox_operation_check
    CHECK (operation IN ('runtime.routing_evaluation_requested','runtime.routing_evaluation_case_recorded',
        'runtime.routing_evaluation_completed'));
ALTER TABLE platform_agent.routing_evaluation_outbox ADD CONSTRAINT routing_evaluation_outbox_run_id_operation_case_index_key
    UNIQUE (run_id,operation,case_index);
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE total integer; recorded integer;
BEGIN
    SELECT jsonb_array_length(payload->'cases') INTO total FROM platform_agent.routing_evaluation_runs
    WHERE id=NEW.run_id AND actor_id=NEW.actor_id AND trace_id=NEW.trace_id;
    IF total IS NULL THEN
        RAISE EXCEPTION 'routing evaluation event source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.operation='runtime.routing_evaluation_requested' AND NEW.case_index<>-1)
        OR (NEW.operation='runtime.routing_evaluation_completed' AND NEW.case_index<>-1)
        OR (NEW.operation='runtime.routing_evaluation_case_recorded' AND (NEW.case_index<0
            OR NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_results
                WHERE run_id=NEW.run_id AND case_index=NEW.case_index
                AND created_at=(NEW.payload->>'occurred_at')::timestamptz))) THEN
        RAISE EXCEPTION 'routing evaluation event stage mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.operation='runtime.routing_evaluation_completed' THEN
        SELECT count(*) INTO recorded FROM platform_agent.routing_evaluation_results
        WHERE run_id=NEW.run_id;
        IF recorded<>total THEN
            RAISE EXCEPTION 'routing evaluation incomplete' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_result_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE run platform_agent.routing_evaluation_runs%ROWTYPE;
BEGIN
    SELECT * INTO run FROM platform_agent.routing_evaluation_runs WHERE id=NEW.run_id;
    IF run.id IS NULL OR run.integrity_hash<>NEW.run_hash OR run.actor_id<>NEW.actor_id
        OR run.trace_id<>NEW.trace_id
        OR NEW.case_index>=jsonb_array_length(run.payload->'cases') THEN
        RAISE EXCEPTION 'routing evaluation result source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.conversation_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.heads conversation
        WHERE conversation.id=NEW.conversation_id AND conversation.owner_id=run.actor_id
        AND conversation.configuration_id=run.configuration_id
        AND conversation.agent_version_id=run.agent_version_id
        AND conversation.agent_hash=run.agent_hash AND conversation.mode='candidate_test') THEN
        RAISE EXCEPTION 'routing evaluation conversation mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.turn_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.turns turn
        WHERE turn.id=NEW.turn_id AND turn.conversation_id=NEW.conversation_id
        AND turn.owner_id=run.actor_id AND turn.agent_version_id=run.agent_version_id) THEN
        RAISE EXCEPTION 'routing evaluation turn mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.response_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.assistant_responses response
        WHERE response.id=NEW.response_id AND response.turn_id=NEW.turn_id
        AND response.conversation_id=NEW.conversation_id AND response.owner_id=run.actor_id
        AND response.integrity_hash=NEW.response_hash) THEN
        RAISE EXCEPTION 'routing evaluation response mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
ALTER TABLE platform_agent.routing_evaluation_results DROP CONSTRAINT IF EXISTS routing_evaluation_results_follow_up_check;
ALTER TABLE platform_agent.routing_evaluation_results DROP CONSTRAINT IF EXISTS routing_evaluation_results_verdict_check;
ALTER TABLE platform_agent.routing_evaluation_results ADD CONSTRAINT routing_evaluation_results_verdict_check
    CHECK (verdict IN ('passed','failed','error'));
ALTER TABLE platform_agent.routing_evaluation_results
    DROP COLUMN IF EXISTS follow_up_response_hash,
    DROP COLUMN IF EXISTS follow_up_response_id,
    DROP COLUMN IF EXISTS follow_up_turn_id;
