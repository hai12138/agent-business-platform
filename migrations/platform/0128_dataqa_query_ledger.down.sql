-- Disposable fixture only: retained ledger rows block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataqa.query_ledger) THEN
        RAISE EXCEPTION 'retained 问数 query ledger rows block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP TABLE platform_dataqa.query_ledger;
DROP FUNCTION platform_dataqa.immutable_ledger();
