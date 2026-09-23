-- Disposable fixtures only; operational rollback retains pending jobs and discovery evidence.
DROP TABLE IF EXISTS platform_discovery_job.outbox RESTRICT;
DROP TABLE IF EXISTS platform_discovery_job.jobs RESTRICT;
DROP FUNCTION IF EXISTS platform_discovery_job.guard_job() RESTRICT;
DROP FUNCTION IF EXISTS platform_discovery_job.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_discovery_job RESTRICT;
