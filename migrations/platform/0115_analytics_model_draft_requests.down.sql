-- Disposable fixture only: retained draft requests block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_process_analytics.draft_request) THEN
        RAISE EXCEPTION 'analytics draft requests retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_process_analytics.evaluation_run DROP COLUMN restricted_user_id;
DROP TABLE platform_process_analytics.draft_request;
