-- Disposable fixtures only. Operational rollback retains runs and uncertain external effects.
DROP TABLE IF EXISTS platform_capability_test.outbox RESTRICT;
DROP TABLE IF EXISTS platform_capability_test.runs RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_test.guard_run() RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_test.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_capability_test RESTRICT;
