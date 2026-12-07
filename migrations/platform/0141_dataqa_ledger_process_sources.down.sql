-- Refuses while any ledger row records process sources (the audit trail is append-only).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataqa.query_ledger WHERE process_sources IS NOT NULL) THEN
        RAISE EXCEPTION 'query ledger rows with process sources exist';
    END IF;
END $$;
ALTER TABLE platform_dataqa.query_ledger DROP COLUMN process_sources;
