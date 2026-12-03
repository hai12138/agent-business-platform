-- Disposable fixture only: retained publications or view sets block this down.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_dataqa.publication)
       OR EXISTS (SELECT 1 FROM platform_dataqa.view_set) THEN
        RAISE EXCEPTION 'retained 问数 publications block this down' USING ERRCODE = '23514';
    END IF;
END $$;
DROP TABLE platform_dataqa.view_set;
DROP TABLE platform_dataqa.publication;
DROP FUNCTION platform_dataqa.immutable_publication();
DROP SCHEMA platform_dataqa;
