-- Disposable fixture only: configured REST settings block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataset.sync_config
               WHERE page_size IS NOT NULL OR requests_per_second IS NOT NULL) THEN
        RAISE EXCEPTION 'retained REST sync settings block this down' USING ERRCODE = '23514';
    END IF;
END $$;
ALTER TABLE platform_dataset.sync_config DROP COLUMN page_size, DROP COLUMN requests_per_second;
