-- Disposable fixture only: recorded action_choice rounds block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_follow_ups WHERE kind='action_choice') THEN
        RAISE EXCEPTION 'routing evaluation action_choice follow-ups retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_agent.routing_evaluation_follow_ups DROP CONSTRAINT IF EXISTS routing_evaluation_follow_ups_kind_check;
ALTER TABLE platform_agent.routing_evaluation_follow_ups ADD CONSTRAINT routing_evaluation_follow_ups_kind_check
    CHECK (kind IN ('candidate_choice','supplement','field_values'));
