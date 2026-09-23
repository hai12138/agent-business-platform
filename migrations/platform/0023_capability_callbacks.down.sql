-- Disposable fixtures only. Operational rollback preserves receipts, waits and unknown effects.
DROP TABLE IF EXISTS platform_capability_callback.outbox RESTRICT;
DROP TABLE IF EXISTS platform_capability_callback.receipts RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_callback.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_capability_callback RESTRICT;
