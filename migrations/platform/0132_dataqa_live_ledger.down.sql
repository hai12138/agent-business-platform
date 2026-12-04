-- Disposable fixture only. Operational rollback retains the live query ledger facts.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataqa.query_ledger WHERE execution_path IS NOT NULL) THEN
        RAISE EXCEPTION 'live query ledger facts retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_dataqa.query_ledger DROP COLUMN execution_path, DROP COLUMN fetched_rows, DROP COLUMN source_ms;
