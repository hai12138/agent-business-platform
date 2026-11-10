-- CR-PLATFORM-SIMPLIFY-001 A9 rollback: drop only the additive requester columns.
ALTER TABLE IF EXISTS platform_provider_execution.claim
    DROP CONSTRAINT IF EXISTS claim_requested_by_payload;
ALTER TABLE IF EXISTS platform_provider_execution.claim
    DROP COLUMN IF EXISTS requested_by;
ALTER TABLE IF EXISTS platform_model_credentials.binding_revision
    DROP COLUMN IF EXISTS requested_by;
ALTER TABLE IF EXISTS platform_model_credentials.connection_test
    DROP COLUMN IF EXISTS requested_by;
