-- Refuses while any ledger row records the `process` path (the audit trail is append-only).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataqa.query_ledger WHERE execution_path = 'process') THEN
        RAISE EXCEPTION 'query ledger rows with execution path process exist';
    END IF;
END $$;
ALTER TABLE platform_dataqa.query_ledger
    DROP CONSTRAINT query_ledger_execution_path_check,
    ADD CONSTRAINT query_ledger_execution_path_check
        CHECK (execution_path IN ('stored', 'pushdown', 'temp', 'cache'));
