-- Rollback only while all newly owned tables are empty. Never remove runtime evidence.
DO $$ DECLARE name text; found boolean; BEGIN
 FOREACH name IN ARRAY ARRAY['sla_read','sla_notice','sla_timer_state','sla_occurrence','sla_subscription','sla_control','sla_activation','sla_outbox'] LOOP
 EXECUTE format('SELECT EXISTS(SELECT 1 FROM platform_plugins.%I)',name) INTO found;
 IF found THEN RAISE EXCEPTION 'retained_sla_evidence_prevents_down'; END IF;
 END LOOP; END $$;
DROP TABLE platform_plugins.sla_read;
DROP TABLE platform_plugins.sla_notice;
DROP TABLE platform_plugins.sla_timer_state;
DROP TABLE platform_plugins.sla_occurrence;
DROP TABLE platform_plugins.sla_subscription;
DROP TABLE platform_plugins.sla_control;
DROP TABLE platform_plugins.sla_activation;
DROP TABLE platform_plugins.sla_outbox;
DROP FUNCTION platform_plugins.sla_atomic_guard();
DROP FUNCTION platform_plugins.sla_source_guard();
