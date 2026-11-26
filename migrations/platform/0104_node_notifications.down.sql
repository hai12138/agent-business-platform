DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_runtime.node_notifications) THEN
        RAISE EXCEPTION 'retain node notifications' USING ERRCODE = 'P1004';
    END IF;
END; $$;
DROP TABLE platform_runtime.node_notification_runs;
DROP TABLE platform_runtime.node_notifications;
