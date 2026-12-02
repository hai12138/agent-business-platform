-- Disposable fixture only: retained browser steps block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_browser.step) THEN
        RAISE EXCEPTION 'browser steps retained';
    END IF;
END $downgrade$;
DROP SCHEMA platform_browser CASCADE;
