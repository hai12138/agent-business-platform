-- Empty owned-test rollback only; never discard retained policy/evidence facts.
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_business_policy.heads) THEN
        RAISE EXCEPTION 'retained policy history prevents rollback' USING ERRCODE='23514';
    END IF;
END; $$;
DROP TRIGGER mutation_evidence ON platform_business_policy.heads;
ALTER TABLE platform_business_policy.command_receipts DROP CONSTRAINT complete_command_evidence;
DROP TABLE platform_business_policy.outbox, platform_business_policy.audit,
    platform_business_policy.command_receipts;
DROP FUNCTION platform_business_policy.receipt_source(), platform_business_policy.mutation_evidence();
