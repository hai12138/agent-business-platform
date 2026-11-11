-- Disposable fixture only. Operational rollback retains routing evaluation evidence.
-- No CASCADE: any unknown downstream reference aborts this entire migration transaction.
DROP TABLE IF EXISTS platform_agent.routing_evaluation_outbox;
DROP TABLE IF EXISTS platform_agent.routing_evaluation_results;
DROP TABLE IF EXISTS platform_agent.routing_evaluation_runs;
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_result_event_complete();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_run_event_complete();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_event_guard();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_result_guard();
DROP FUNCTION IF EXISTS platform_agent.routing_evaluation_run_source_guard();
