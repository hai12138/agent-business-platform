-- Disposable tests only. Operational rollback preserves detection and publication history.
DROP TABLE IF EXISTS platform_integration.discovery_outbox RESTRICT;
DROP TABLE IF EXISTS platform_integration.discovery_runs RESTRICT;
