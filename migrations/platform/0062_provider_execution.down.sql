-- Owned disposable fixtures only; operational rollback retains budget and call history.
DROP TABLE platform_provider_execution.outbox RESTRICT;
DROP TABLE platform_provider_execution.completion RESTRICT;
DROP TABLE platform_provider_execution.claim RESTRICT;
DROP TABLE platform_provider_execution.revocation RESTRICT;
DROP TABLE platform_provider_execution.admission RESTRICT;
DROP FUNCTION platform_provider_execution.atomic_guard() RESTRICT;
DROP FUNCTION platform_provider_execution.event_guard() RESTRICT;
DROP FUNCTION platform_provider_execution.source_guard() RESTRICT;
DROP FUNCTION platform_provider_execution.immutable() RESTRICT;
DROP SCHEMA platform_provider_execution RESTRICT;
