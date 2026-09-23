-- Disposable fixtures only. Operational rollback retains source and binding history.
DROP TABLE IF EXISTS platform_integration.outbox RESTRICT;
DROP TABLE IF EXISTS platform_integration.bindings RESTRICT;
DROP TABLE IF EXISTS platform_integration.sources RESTRICT;
DROP FUNCTION IF EXISTS platform_integration.guard_source() RESTRICT;
DROP FUNCTION IF EXISTS platform_integration.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_integration RESTRICT;
