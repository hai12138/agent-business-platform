-- D5: immutable record of every automatic follow-up round of an evaluation case (1-3).
CREATE TABLE IF NOT EXISTS platform_agent.routing_evaluation_follow_ups (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES platform_agent.routing_evaluation_runs(id) ON DELETE RESTRICT,
    case_index integer NOT NULL CHECK (case_index BETWEEN 0 AND 49),
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    round smallint NOT NULL CHECK (round BETWEEN 1 AND 3),
    turn_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind IN ('candidate_choice','supplement')),
    text text NOT NULL CHECK (char_length(text) BETWEEN 1 AND 2000 AND text ~ '[^[:space:]]'),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    UNIQUE (run_id, case_index, round)
);
CREATE OR REPLACE FUNCTION platform_agent.routing_evaluation_follow_up_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_conversations link
        WHERE link.run_id=NEW.run_id AND link.case_index=NEW.case_index
        AND link.conversation_id=NEW.conversation_id) THEN
        RAISE EXCEPTION 'routing evaluation follow-up conversation mismatch' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turns turn
        JOIN platform_conversation.session_runs session ON session.turn_id=turn.id
        JOIN platform_conversation.session_run_endings ending ON ending.run_id=session.id
        WHERE turn.id=NEW.turn_id AND turn.conversation_id=NEW.conversation_id
        AND ending.status='completed') THEN
        RAISE EXCEPTION 'routing evaluation follow-up turn must be a completed turn of the conversation' USING ERRCODE='23514';
    END IF;
    IF NEW.round<>COALESCE((SELECT max(round) FROM platform_agent.routing_evaluation_follow_ups
        WHERE run_id=NEW.run_id AND case_index=NEW.case_index),0)+1 THEN
        RAISE EXCEPTION 'routing evaluation follow-up rounds must be consecutive' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER routing_evaluation_follow_up_source BEFORE INSERT ON platform_agent.routing_evaluation_follow_ups
FOR EACH ROW EXECUTE FUNCTION platform_agent.routing_evaluation_follow_up_guard();
CREATE OR REPLACE TRIGGER routing_evaluation_follow_up_change BEFORE UPDATE OR DELETE ON platform_agent.routing_evaluation_follow_ups
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER routing_evaluation_follow_up_truncate BEFORE TRUNCATE ON platform_agent.routing_evaluation_follow_ups
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
