-- Disposable fixture only: retained analytics models block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_process_analytics.model_draft)
       OR EXISTS (SELECT 1 FROM platform_process_analytics.model_version) THEN
        RAISE EXCEPTION 'process analytics models retained';
    END IF;
END $downgrade$;
DROP SCHEMA platform_process_analytics CASCADE;
