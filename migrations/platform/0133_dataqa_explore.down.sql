-- Disposable fixture only. Operational rollback retains explore ledger facts and requests.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataqa.explore_request)
       OR EXISTS (SELECT 1 FROM platform_dataqa.query_ledger WHERE query_kind = 'explore') THEN
        RAISE EXCEPTION 'explore facts retained';
    END IF;
END $downgrade$;
DROP TABLE platform_dataqa.explore_request;
ALTER TABLE platform_dataqa.query_ledger DROP CONSTRAINT query_ledger_explore_pair_check,
    DROP COLUMN query_kind, DROP COLUMN explore_kind, DROP COLUMN detail_rows;
