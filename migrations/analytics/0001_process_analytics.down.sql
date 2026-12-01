-- Disposable fixture only: projected data is derived and rebuildable, but a populated store is kept.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM analytics.process_instance LIMIT 1) THEN
        RAISE EXCEPTION 'retained process analytics rows block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP SCHEMA analytics_views CASCADE;
DROP SCHEMA analytics CASCADE;
