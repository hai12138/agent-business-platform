-- Disposable fixture only: recorded field_values rounds block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_follow_ups WHERE kind='field_values') THEN
        RAISE EXCEPTION 'routing evaluation field_values follow-ups retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_agent.routing_evaluation_follow_ups DROP CONSTRAINT IF EXISTS routing_evaluation_follow_ups_kind_check;
ALTER TABLE platform_agent.routing_evaluation_follow_ups ADD CONSTRAINT routing_evaluation_follow_ups_kind_check
    CHECK (kind IN ('candidate_choice','supplement'));
