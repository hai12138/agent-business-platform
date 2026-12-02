-- Disposable fixture only: projected limits are derived, but a store holding limits is kept.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM analytics.node_fact WHERE time_limit_seconds IS NOT NULL)
       OR EXISTS (SELECT 1 FROM analytics.process_instance WHERE time_limit_seconds IS NOT NULL) THEN
        RAISE EXCEPTION 'retained time limits block this down' USING ERRCODE = '23514';
    END IF;
END $$;
ALTER TABLE analytics.node_fact DROP COLUMN time_limit_seconds CASCADE;
ALTER TABLE analytics.process_instance DROP COLUMN time_limit_seconds CASCADE;
