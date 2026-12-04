-- Stage E4: live 问数 queries record how they ran (no values): execution path, rows fetched per
-- dataset (counts only), time spent at the source, and whether the result came from the cache.
ALTER TABLE platform_dataqa.query_ledger
    ADD COLUMN execution_path text NULL CHECK (execution_path IN ('stored', 'pushdown', 'temp', 'cache')),
    ADD COLUMN fetched_rows jsonb NULL CHECK (fetched_rows IS NULL OR jsonb_typeof(fetched_rows) = 'object'),
    ADD COLUMN source_ms integer NULL CHECK (source_ms IS NULL OR source_ms >= 0);
