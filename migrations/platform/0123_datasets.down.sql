-- Disposable fixture only: datasets are tenant resources; retained rows block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataset.datasets LIMIT 1)
       OR EXISTS (SELECT 1 FROM platform_dataset.dataset_jobs LIMIT 1) THEN
        RAISE EXCEPTION 'retained datasets block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP SCHEMA platform_dataset CASCADE;
