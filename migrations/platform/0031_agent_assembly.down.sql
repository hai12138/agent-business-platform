-- Disposable fixture only. Operational rollback retains Agent revisions, versions and events.
-- Every statement shares one transaction; unknown downstream references prevent rollback.
DROP TABLE IF EXISTS platform_agent.outbox;
DROP TABLE IF EXISTS platform_agent.version_capabilities;
DROP TABLE IF EXISTS platform_agent.versions;
ALTER TABLE IF EXISTS platform_agent.agents DROP CONSTRAINT IF EXISTS agent_current_revision_fk;
DROP TABLE IF EXISTS platform_agent.revisions;
DROP TABLE IF EXISTS platform_agent.agents;
DROP FUNCTION IF EXISTS platform_agent.version_capabilities_complete();
DROP FUNCTION IF EXISTS platform_agent.capability_source_guard();
DROP FUNCTION IF EXISTS platform_agent.version_source_guard();
DROP FUNCTION IF EXISTS platform_agent.revision_source_guard();
DROP FUNCTION IF EXISTS platform_agent.draft_guard();
DROP FUNCTION IF EXISTS platform_agent.reject_change();
DROP SCHEMA IF EXISTS platform_agent;
