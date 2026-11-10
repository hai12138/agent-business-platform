-- CR-PLATFORM-SIMPLIFY-001 3b-3a rollback: drop only the additive approval objects.
DROP TRIGGER IF EXISTS model_approval_outbox_no_truncate
    ON platform_provider_execution.model_approval_outbox;
DROP TRIGGER IF EXISTS model_approval_outbox_immutable
    ON platform_provider_execution.model_approval_outbox;
DROP TRIGGER IF EXISTS model_approval_revision_immutable
    ON platform_provider_execution.model_approval_revision;
DROP TRIGGER IF EXISTS model_approval_outbox_event
    ON platform_provider_execution.model_approval_outbox;
DROP TRIGGER IF EXISTS model_approval_guard
    ON platform_provider_execution.model_approval;
DROP FUNCTION IF EXISTS platform_provider_execution.model_approval_event_guard();
DROP FUNCTION IF EXISTS platform_provider_execution.model_approval_guard();
DROP TABLE IF EXISTS platform_provider_execution.model_approval_outbox;
DROP TABLE IF EXISTS platform_provider_execution.model_approval_revision;
DROP TABLE IF EXISTS platform_provider_execution.model_approval;
