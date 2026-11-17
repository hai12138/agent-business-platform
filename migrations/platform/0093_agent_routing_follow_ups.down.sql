-- Disposable fixture only: recorded follow-up rounds block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_follow_ups) THEN
        RAISE EXCEPTION 'routing evaluation follow-ups retained';
    END IF;
END $downgrade$;
DROP TRIGGER IF EXISTS routing_evaluation_follow_up_truncate ON platform_agent.routing_evaluation_follow_ups;
DROP TABLE IF EXISTS platform_agent.routing_evaluation_follow_ups;
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_follow_up_guard();
