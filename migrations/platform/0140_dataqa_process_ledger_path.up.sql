-- Stage E6: 问数 queries over this platform's process data record the execution path `process`
-- (no values are recorded; the path only says the process side was scoped at query time).
ALTER TABLE platform_dataqa.query_ledger
    DROP CONSTRAINT query_ledger_execution_path_check,
    ADD CONSTRAINT query_ledger_execution_path_check
        CHECK (execution_path IN ('stored', 'pushdown', 'temp', 'cache', 'process'));
