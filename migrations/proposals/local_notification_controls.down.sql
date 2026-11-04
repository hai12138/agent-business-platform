DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM platform_plugins.runtime_control)
 OR EXISTS(SELECT 1 FROM platform_plugins.runtime_subscription)
 OR EXISTS(SELECT 1 FROM platform_plugins.notification_read)
 OR EXISTS(SELECT 1 FROM platform_plugins.control_outbox)
 THEN RAISE EXCEPTION 'notification controls and reads must be retained'; END IF;
END $$;
DROP TRIGGER activation_controls ON platform_plugins.runtime_activation;
DROP FUNCTION platform_plugins.activation_controls_guard();
DROP TABLE platform_plugins.control_outbox,platform_plugins.notification_read,
 platform_plugins.runtime_subscription,platform_plugins.runtime_control;
DROP FUNCTION platform_plugins.control_atomic_guard();
DROP FUNCTION platform_plugins.control_source_guard();
