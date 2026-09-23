-- Disposable fixtures only; operational rollback retains intent, observations and unknown effects.
DROP TABLE IF EXISTS platform_capability_operation.outbox RESTRICT;
DROP TABLE IF EXISTS platform_capability_operation.operations RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_operation.guard_operation() RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_operation.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_capability_operation RESTRICT;
