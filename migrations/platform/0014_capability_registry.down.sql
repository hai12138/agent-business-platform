-- Disposable fixture rollback only; operational rollback preserves published facts and events.
-- RESTRICT plus the runner's single transaction protects unknown downstream references.
DROP TABLE IF EXISTS platform_capability.outbox RESTRICT;
DROP TABLE IF EXISTS platform_capability.catalog RESTRICT;
DROP FUNCTION IF EXISTS platform_capability.guard_catalog() RESTRICT;
DROP FUNCTION IF EXISTS platform_capability.reject_event_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_capability RESTRICT;
