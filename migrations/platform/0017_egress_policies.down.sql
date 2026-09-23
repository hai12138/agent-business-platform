-- Disposable tests only; production rollback retains policy and event history.
DROP TABLE IF EXISTS platform_egress.outbox RESTRICT;
DROP TABLE IF EXISTS platform_egress.policies RESTRICT;
DROP FUNCTION IF EXISTS platform_egress.guard_policy() RESTRICT;
DROP FUNCTION IF EXISTS platform_egress.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_egress RESTRICT;
