-- Disposable fixture only: registered external tables or ext_ schemas block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM analytics.ext_tables LIMIT 1)
       OR EXISTS (SELECT 1 FROM pg_namespace WHERE nspname LIKE 'ext\_%') THEN
        RAISE EXCEPTION 'retained external datasets block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP FUNCTION analytics.create_ext_schema(text);
DROP TABLE analytics.ext_tables;
