-- Operational rollback retains targeted invocations and their restrictive historical references.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.invocations
        WHERE target_instance_id IS NOT NULL OR target_task_id IS NOT NULL) THEN
        RAISE EXCEPTION 'retain targeted Query history' USING ERRCODE='P1004';
    END IF;
END; $$;
DROP TRIGGER IF EXISTS query_receipt_target ON platform_agent.query_receipts;
DROP FUNCTION IF EXISTS platform_agent.query_receipt_target_guard() RESTRICT;
DROP TRIGGER IF EXISTS invocation_target ON platform_agent.invocations;
DROP FUNCTION IF EXISTS platform_agent.invocation_target_guard() RESTRICT;
ALTER TABLE platform_agent.invocations
    DROP COLUMN IF EXISTS target_task_id RESTRICT,
    DROP COLUMN IF EXISTS target_instance_id RESTRICT;
