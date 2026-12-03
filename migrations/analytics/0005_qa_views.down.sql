-- Disposable fixture only: existing qa_ schemas block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname LIKE 'qa\_%') THEN
        RAISE EXCEPTION 'retained qa_ schemas block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP FUNCTION analytics.create_qa_schema(text, text);
