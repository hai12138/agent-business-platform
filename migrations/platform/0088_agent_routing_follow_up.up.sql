-- CR-PLATFORM-SIMPLIFY-001 5m: follow-up turn on a routing evaluation result, verdict passed_after_follow_up,
-- immutable manual overrides, and links of extra chat turns to a case conversation.
ALTER TABLE platform_agent.routing_evaluation_results
    ADD COLUMN IF NOT EXISTS follow_up_turn_id uuid REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS follow_up_response_id uuid REFERENCES platform_conversation.assistant_responses(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS follow_up_response_hash text CHECK (follow_up_response_hash ~ '^[a-f0-9]{64}$');
ALTER TABLE platform_agent.routing_evaluation_results DROP CONSTRAINT IF EXISTS routing_evaluation_results_verdict_check;
ALTER TABLE platform_agent.routing_evaluation_results ADD CONSTRAINT routing_evaluation_results_verdict_check
    CHECK (verdict IN ('passed','passed_after_follow_up','failed','error'));
ALTER TABLE platform_agent.routing_evaluation_results ADD CONSTRAINT routing_evaluation_results_follow_up_check
    CHECK ((verdict<>'passed_after_follow_up' OR follow_up_response_id IS NOT NULL)
        AND ((follow_up_turn_id IS NULL)=(follow_up_response_id IS NULL))
        AND ((follow_up_response_id IS NULL)=(follow_up_response_hash IS NULL)));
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
    IF NEW.follow_up_turn_id IS NOT NULL AND (NEW.conversation_id IS NULL OR NOT EXISTS (
        SELECT 1 FROM platform_conversation.turns turn
        WHERE turn.id=NEW.follow_up_turn_id AND turn.conversation_id=NEW.conversation_id
        AND turn.owner_id=run.actor_id AND turn.agent_version_id=run.agent_version_id
        AND turn.id<>NEW.turn_id)) THEN
        RAISE EXCEPTION 'routing evaluation follow-up turn mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.follow_up_response_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.assistant_responses response
        WHERE response.id=NEW.follow_up_response_id AND response.turn_id=NEW.follow_up_turn_id
        AND response.conversation_id=NEW.conversation_id AND response.owner_id=run.actor_id
        AND response.integrity_hash=NEW.follow_up_response_hash) THEN
        RAISE EXCEPTION 'routing evaluation follow-up response mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

ALTER TABLE platform_agent.routing_evaluation_outbox DROP CONSTRAINT IF EXISTS routing_evaluation_outbox_operation_check;
ALTER TABLE platform_agent.routing_evaluation_outbox ADD CONSTRAINT routing_evaluation_outbox_operation_check
    CHECK (operation IN ('runtime.routing_evaluation_requested','runtime.routing_evaluation_case_recorded',
        'runtime.routing_evaluation_completed','runtime.routing_evaluation_override_recorded',
        'runtime.routing_evaluation_chat_turn_added'));
ALTER TABLE platform_agent.routing_evaluation_outbox DROP CONSTRAINT IF EXISTS routing_evaluation_outbox_run_id_operation_case_index_key;
CREATE UNIQUE INDEX IF NOT EXISTS routing_evaluation_outbox_once
    ON platform_agent.routing_evaluation_outbox (run_id,operation,case_index)
    WHERE operation IN ('runtime.routing_evaluation_requested','runtime.routing_evaluation_case_recorded',
        'runtime.routing_evaluation_completed');

CREATE TABLE IF NOT EXISTS platform_agent.routing_evaluation_overrides (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL,
    run_hash text NOT NULL CHECK (run_hash ~ '^[a-f0-9]{64}$'),
    case_index integer NOT NULL CHECK (case_index BETWEEN 0 AND 49),
    action text NOT NULL CHECK (action IN ('pass','revoke')),
    reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 500),
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160 AND key ~ '^[A-Za-z0-9.:-]+$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (run_id,actor_id,key),
    FOREIGN KEY (run_id,run_hash) REFERENCES platform_agent.routing_evaluation_runs(id,integrity_hash)
        ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND payload->>'run_hash'=run_hash AND (payload->>'case_index')::integer=case_index
        AND payload->>'action'=action AND payload->>'reason'=reason
        AND payload->>'idempotency_key'=key
        AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.routing_evaluation_chat_turns (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES platform_agent.routing_evaluation_runs(id) ON DELETE RESTRICT,
    case_index integer NOT NULL CHECK (case_index BETWEEN 0 AND 49),
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_override_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE run platform_agent.routing_evaluation_runs%ROWTYPE; automatic text; latest text;
BEGIN
    SELECT * INTO run FROM platform_agent.routing_evaluation_runs WHERE id=NEW.run_id;
    IF run.id IS NULL OR run.integrity_hash<>NEW.run_hash OR run.actor_id<>NEW.actor_id
        OR NEW.case_index>=jsonb_array_length(run.payload->'cases')
        OR (SELECT count(*) FROM platform_agent.routing_evaluation_results WHERE run_id=NEW.run_id)
            <jsonb_array_length(run.payload->'cases') THEN
        RAISE EXCEPTION 'routing evaluation override source mismatch' USING ERRCODE='23514';
    END IF;
    SELECT verdict INTO automatic FROM platform_agent.routing_evaluation_results
    WHERE run_id=NEW.run_id AND case_index=NEW.case_index;
    SELECT action INTO latest FROM platform_agent.routing_evaluation_overrides
    WHERE run_id=NEW.run_id AND case_index=NEW.case_index ORDER BY created_at DESC, id DESC LIMIT 1;
    IF NEW.action='pass' AND (automatic NOT IN ('failed','error') OR latest='pass') THEN
        RAISE EXCEPTION 'routing evaluation override pass not allowed' USING ERRCODE='23514';
    END IF;
    IF NEW.action='revoke' AND latest IS DISTINCT FROM 'pass' THEN
        RAISE EXCEPTION 'routing evaluation override revoke not allowed' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_chat_turn_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE run platform_agent.routing_evaluation_runs%ROWTYPE;
BEGIN
    SELECT * INTO run FROM platform_agent.routing_evaluation_runs WHERE id=NEW.run_id;
    IF run.id IS NULL OR run.actor_id<>NEW.actor_id
        OR NEW.case_index>=jsonb_array_length(run.payload->'cases')
        OR (SELECT count(*) FROM platform_agent.routing_evaluation_results WHERE run_id=NEW.run_id)
            <jsonb_array_length(run.payload->'cases')
        OR NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_results result
            WHERE result.run_id=NEW.run_id AND result.case_index=NEW.case_index
            AND result.conversation_id=NEW.conversation_id)
        OR NOT EXISTS (SELECT 1 FROM platform_conversation.turns turn
            WHERE turn.id=NEW.turn_id AND turn.conversation_id=NEW.conversation_id
            AND turn.owner_id=run.actor_id) THEN
        RAISE EXCEPTION 'routing evaluation chat turn source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE total integer; recorded integer;
BEGIN
    SELECT jsonb_array_length(payload->'cases') INTO total FROM platform_agent.routing_evaluation_runs
    WHERE id=NEW.run_id AND actor_id=NEW.actor_id
        AND (trace_id=NEW.trace_id OR NEW.operation IN
            ('runtime.routing_evaluation_override_recorded','runtime.routing_evaluation_chat_turn_added'));
    IF total IS NULL THEN
        RAISE EXCEPTION 'routing evaluation event source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.operation='runtime.routing_evaluation_requested' AND NEW.case_index<>-1)
        OR (NEW.operation='runtime.routing_evaluation_completed' AND NEW.case_index<>-1)
        OR (NEW.operation='runtime.routing_evaluation_case_recorded' AND (NEW.case_index<0
            OR NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_results
                WHERE run_id=NEW.run_id AND case_index=NEW.case_index
                AND created_at=(NEW.payload->>'occurred_at')::timestamptz)))
        OR (NEW.operation='runtime.routing_evaluation_override_recorded' AND (NEW.case_index<0
            OR NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_overrides
                WHERE run_id=NEW.run_id AND case_index=NEW.case_index
                AND created_at=(NEW.payload->>'occurred_at')::timestamptz)))
        OR (NEW.operation='runtime.routing_evaluation_chat_turn_added' AND (NEW.case_index<0
            OR NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_chat_turns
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
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_override_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_outbox
        WHERE run_id=NEW.run_id AND operation='runtime.routing_evaluation_override_recorded'
        AND case_index=NEW.case_index AND actor_id=NEW.actor_id
        AND (payload->>'occurred_at')::timestamptz=NEW.created_at) THEN
        RAISE EXCEPTION 'routing evaluation override event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_chat_turn_event_complete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_outbox
        WHERE run_id=NEW.run_id AND operation='runtime.routing_evaluation_chat_turn_added'
        AND case_index=NEW.case_index AND actor_id=NEW.actor_id
        AND (payload->>'occurred_at')::timestamptz=NEW.created_at) THEN
        RAISE EXCEPTION 'routing evaluation chat turn event required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER routing_evaluation_override_source BEFORE INSERT ON platform_agent.routing_evaluation_overrides
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_evaluation_override_guard();
CREATE OR REPLACE TRIGGER routing_evaluation_override_change BEFORE UPDATE OR DELETE ON platform_agent.routing_evaluation_overrides
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_evaluation_override_truncate BEFORE TRUNCATE ON platform_agent.routing_evaluation_overrides
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS routing_evaluation_override_event ON platform_agent.routing_evaluation_overrides;
CREATE CONSTRAINT TRIGGER routing_evaluation_override_event AFTER INSERT ON platform_agent.routing_evaluation_overrides
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.routing_evaluation_override_event_complete();
CREATE OR REPLACE TRIGGER routing_evaluation_chat_turn_source BEFORE INSERT ON platform_agent.routing_evaluation_chat_turns
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_evaluation_chat_turn_guard();
CREATE OR REPLACE TRIGGER routing_evaluation_chat_turn_change BEFORE UPDATE OR DELETE ON platform_agent.routing_evaluation_chat_turns
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER routing_evaluation_chat_turn_truncate BEFORE TRUNCATE ON platform_agent.routing_evaluation_chat_turns
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS routing_evaluation_chat_turn_event ON platform_agent.routing_evaluation_chat_turns;
CREATE CONSTRAINT TRIGGER routing_evaluation_chat_turn_event AFTER INSERT ON platform_agent.routing_evaluation_chat_turns
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.routing_evaluation_chat_turn_event_complete();
