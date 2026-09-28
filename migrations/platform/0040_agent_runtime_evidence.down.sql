-- Disposable fixture only. Operational rollback retains TEST claims, evidence and audit history.
-- No CASCADE: any unknown downstream reference aborts this entire migration transaction.
DROP TABLE IF EXISTS platform_agent.runtime_evidence_outbox;
DROP TABLE IF EXISTS platform_agent.runtime_test_results;
DROP TABLE IF EXISTS platform_agent.runtime_test_dispatches;
DROP TABLE IF EXISTS platform_agent.runtime_test_attempts;
DROP TABLE IF EXISTS platform_agent.runtime_test_claims;
DROP FUNCTION IF EXISTS platform_agent.runtime_test_stage_event_complete();
DROP FUNCTION IF EXISTS platform_agent.runtime_test_result_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_test_dispatch_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_test_attempt_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_test_claim_event_complete();
DROP FUNCTION IF EXISTS platform_agent.runtime_evidence_event_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_test_claim_source_guard();
