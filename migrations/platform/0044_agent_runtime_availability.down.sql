-- Disposable fixture only; operational rollback closes admission and preserves all facts.
-- Unknown downstream references abort the transaction; no CASCADE or source deletion.
DROP TABLE IF EXISTS platform_agent.runtime_availability_outbox;
ALTER TABLE IF EXISTS platform_agent.runtime_availability DROP CONSTRAINT IF EXISTS availability_current_revision_fk;
DROP TABLE IF EXISTS platform_agent.runtime_availability_revisions;
DROP TABLE IF EXISTS platform_agent.runtime_availability;
DROP FUNCTION IF EXISTS platform_agent.availability_event_complete();
DROP FUNCTION IF EXISTS platform_agent.availability_event_guard();
DROP FUNCTION IF EXISTS platform_agent.availability_revision_guard();
DROP FUNCTION IF EXISTS platform_agent.availability_source_guard();
