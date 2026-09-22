-- Disposable test databases only. Operational rollback stops dispatch and retains all facts.
-- No CASCADE: unknown inbound references must abort the entire down transaction.
DROP TABLE IF EXISTS platform_runtime.outbox;
DROP TABLE IF EXISTS platform_runtime.events;
DROP TABLE IF EXISTS platform_runtime.commands;
DROP TABLE IF EXISTS platform_runtime.instances;
DROP TABLE IF EXISTS platform_runtime.deployments;
DROP FUNCTION IF EXISTS platform_runtime.guard_deployment();
DROP FUNCTION IF EXISTS platform_runtime.reject_evidence_change();
DROP SCHEMA IF EXISTS platform_runtime;
