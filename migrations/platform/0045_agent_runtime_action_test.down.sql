-- Empty/disposable fixtures only. Never downgrade retained Human causes or possible effects.
-- Unknown downstream references abort atomically; no CASCADE or source-history rewrite.
DO $$
BEGIN
    IF to_regclass('platform_agent.runtime_action_test_selections') IS NOT NULL THEN
        IF EXISTS (SELECT 1 FROM platform_agent.runtime_action_test_selections) THEN
            RAISE EXCEPTION 'retained Action TEST causes prevent downgrade' USING ERRCODE='23514';
        END IF;
    END IF;
END; $$;
DROP TABLE IF EXISTS platform_agent.runtime_action_test_outbox;
DROP TABLE IF EXISTS platform_agent.runtime_action_test_deliveries;
DROP TABLE IF EXISTS platform_agent.runtime_action_test_confirmations;
DROP TABLE IF EXISTS platform_agent.runtime_action_test_selections;
DROP FUNCTION IF EXISTS platform_agent.runtime_action_test_event_complete();
DROP FUNCTION IF EXISTS platform_agent.runtime_action_test_event_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_action_test_delivery_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_action_test_confirmation_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_action_test_selection_guard();
