-- Disposable fixture only. Operational rollback retains entry policy and selector history.
-- Restrictive downstream references cause the entire migration transaction to roll back.
DROP TABLE IF EXISTS platform_agent.runtime_configuration_outbox;
DROP TABLE IF EXISTS platform_agent.runtime_entry_subjects;
ALTER TABLE IF EXISTS platform_agent.runtime_configurations DROP CONSTRAINT IF EXISTS runtime_current_revision_fk;
DROP TABLE IF EXISTS platform_agent.runtime_configuration_revisions;
DROP TABLE IF EXISTS platform_agent.runtime_configurations;
DROP FUNCTION IF EXISTS platform_agent.runtime_event_source_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_subjects_complete();
DROP FUNCTION IF EXISTS platform_agent.runtime_subject_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_revision_guard();
DROP FUNCTION IF EXISTS platform_agent.runtime_configuration_guard();
