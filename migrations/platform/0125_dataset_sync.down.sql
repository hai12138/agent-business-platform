-- Disposable fixture only: retained sync configuration, runs and consent block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataset.sync_config)
       OR EXISTS (SELECT 1 FROM platform_dataset.sync_runs)
       OR EXISTS (SELECT 1 FROM platform_dataset.source_storage_consent) THEN
        RAISE EXCEPTION 'retained dataset sync records block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP TABLE platform_dataset.sync_runs;
DROP TABLE platform_dataset.sync_config;
DROP TABLE platform_dataset.source_storage_consent_history;
DROP TABLE platform_dataset.source_storage_consent;
