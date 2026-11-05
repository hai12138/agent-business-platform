-- Empty proposal rollback only. Evidence-bearing installations retain their objects.
DO $$ DECLARE name text; found boolean; BEGIN
 IF EXISTS(SELECT 1 FROM platform_runtime.instances WHERE source IN ('event','schedule')) THEN RAISE EXCEPTION 'retained_trigger_instances'; END IF;
 FOREACH name IN ARRAY ARRAY['trigger_activation','trigger_control','trigger_occurrence','trigger_timer_state','trigger_start_link','trigger_subscription','trigger_outbox'] LOOP
 EXECUTE format('SELECT EXISTS(SELECT 1 FROM platform_plugins.%I)',name) INTO found;
 IF found THEN RAISE EXCEPTION 'retained_trigger_evidence'; END IF;
 END LOOP; END $$;
DROP TRIGGER trigger_start_association ON platform_runtime.instances;
DROP TRIGGER trigger_command_association ON platform_runtime.command_admissions;
DROP FUNCTION platform_plugins.trigger_runtime_association();
ALTER TABLE platform_runtime.instances DROP CONSTRAINT instances_source_check;
ALTER TABLE platform_runtime.instances ADD CONSTRAINT instances_source_check CHECK(source IN ('api','admin_test','conversation'));
DROP TABLE platform_plugins.trigger_start_link;
DROP TABLE platform_plugins.trigger_timer_state;
DROP TABLE platform_plugins.trigger_occurrence;
DROP TABLE platform_plugins.trigger_subscription;
DROP TABLE platform_plugins.trigger_control;
DROP TABLE platform_plugins.trigger_activation;
DROP TABLE platform_plugins.trigger_outbox;
DROP FUNCTION platform_plugins.trigger_atomic_guard();
DROP FUNCTION platform_plugins.trigger_source_guard();
