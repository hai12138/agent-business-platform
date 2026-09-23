-- Disposable fixture rollback only. Production rollback retains unknown effects and all evidence.
DROP TABLE IF EXISTS platform_capability_runtime.outbox RESTRICT;
DROP TABLE IF EXISTS platform_capability_runtime.invocations RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_runtime.guard_invocation() RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_runtime.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_capability_runtime RESTRICT;
