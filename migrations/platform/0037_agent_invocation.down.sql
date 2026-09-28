-- Disposable fixture only. Operational rollback retains invocations, receipts and events.
-- No CASCADE: unknown downstream references prevent every statement from committing.
DROP TABLE IF EXISTS platform_agent.invocation_outbox;
DROP TABLE IF EXISTS platform_agent.query_receipts;
DROP TABLE IF EXISTS platform_agent.invocations;
DROP FUNCTION IF EXISTS platform_agent.invocation_event_guard();
DROP FUNCTION IF EXISTS platform_agent.invocation_source_guard();
