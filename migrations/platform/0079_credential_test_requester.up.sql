-- CR-PLATFORM-SIMPLIFY-001 A9: durable requester for shared TEST credentials.
-- Nullable, no backfill; the custodian owner_id/actor_id and every existing
-- constraint, foreign key and trigger are unchanged. requested_by records the
-- Human who initiated the operation/workload while owner_id/actor_id remain the
-- registered custodian required by composite foreign keys. Guards keep the
-- additive statements safe in scoped fixtures that apply this file before or
-- without the provider_execution schema; the ordered manifest always has it.
ALTER TABLE IF EXISTS platform_model_credentials.connection_test
    ADD COLUMN IF NOT EXISTS requested_by uuid
    REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT;
ALTER TABLE IF EXISTS platform_model_credentials.binding_revision
    ADD COLUMN IF NOT EXISTS requested_by uuid
    REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT;
ALTER TABLE IF EXISTS platform_provider_execution.claim
    ADD COLUMN IF NOT EXISTS requested_by uuid
    REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT;
DO $$
BEGIN
    IF to_regclass('platform_provider_execution.claim') IS NOT NULL
        AND NOT EXISTS (
            SELECT FROM pg_constraint
            WHERE conrelid = to_regclass('platform_provider_execution.claim')
                AND conname = 'claim_requested_by_payload'
        ) THEN
        ALTER TABLE platform_provider_execution.claim
            ADD CONSTRAINT claim_requested_by_payload CHECK (
                (payload->>'requested_by') IS NOT DISTINCT FROM requested_by::text
            );
    END IF;
END $$;
