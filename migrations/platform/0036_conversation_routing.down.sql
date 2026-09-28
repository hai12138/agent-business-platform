-- Operational rollback retains every claim/response and extended Turn revision.
-- Empty fixture rollback restores 0034; unknown downstream references block the transaction.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_conversation.routing_claims)
        OR EXISTS (SELECT 1 FROM platform_conversation.assistant_responses)
        OR EXISTS (SELECT 1 FROM platform_conversation.turn_revisions
            WHERE payload->>'status' IN ('routing','completed','failed')) THEN
        RAISE EXCEPTION 'retain routing history; disable admission instead';
    END IF;
END; $$;
DROP TRIGGER IF EXISTS routing_turn_completion ON platform_conversation.turns;
DROP TABLE IF EXISTS platform_conversation.assistant_responses;
DROP TABLE IF EXISTS platform_conversation.routing_claims;
DROP FUNCTION IF EXISTS platform_conversation.routing_turn_guard();
DROP FUNCTION IF EXISTS platform_conversation.routing_response_guard();
DROP FUNCTION IF EXISTS platform_conversation.routing_claim_guard();
ALTER TABLE platform_conversation.turns DROP CONSTRAINT turns_status_check;
ALTER TABLE platform_conversation.turns ADD CONSTRAINT turns_status_check
    CHECK (status IN ('accepted','cancelled'));
ALTER TABLE platform_conversation.turn_outbox DROP CONSTRAINT turn_outbox_check;
ALTER TABLE platform_conversation.turn_outbox ADD CONSTRAINT turn_outbox_check
    CHECK (((payload->>'id')::uuid=id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'revision')::bigint=revision AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation' IN ('turn.accepted','turn.cancelled')) IS TRUE);
CREATE OR REPLACE FUNCTION platform_conversation.turn_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.status<>'accepted' OR NEW.revision<>1 OR NEW.created_at<>NEW.updated_at THEN
            RAISE EXCEPTION 'initial accepted turn required' USING ERRCODE='23514';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads
            WHERE id=NEW.conversation_id AND revision=NEW.conversation_revision AND status='active'
            AND owner_id=NEW.owner_id AND agent_version_id=NEW.agent_version_id AND agent_hash=NEW.agent_hash) THEN
            RAISE EXCEPTION 'current active conversation source required' USING ERRCODE='23514';
        END IF;
    ELSIF OLD.status<>'accepted' OR NEW.status<>'cancelled' OR NEW.revision<>OLD.revision+1
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'invalid turn revision transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.turn_event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turn_revisions
        WHERE turn_id=NEW.turn_id AND revision=NEW.revision AND owner_id=NEW.actor_id
        AND payload->>'trace_id'=NEW.payload->>'trace_id'
        AND ((revision=1 AND payload->>'status'='accepted' AND NEW.payload->>'operation'='turn.accepted')
            OR (revision>1 AND payload->>'status'='cancelled' AND NEW.payload->>'operation'='turn.cancelled'))) THEN
        RAISE EXCEPTION 'turn event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
