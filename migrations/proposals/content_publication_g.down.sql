-- Empty-only owned teardown. Operational rollback retains every durable fact.
LOCK TABLE platform_content.live_source_validation,platform_content.live_publication_command,
 platform_content.live_publication_claim,platform_content.live_validation_report,
 platform_content.live_coverage_acceptance,platform_content.live_publication_result IN ACCESS EXCLUSIVE MODE;
DO $$ DECLARE t text; populated boolean; BEGIN
 FOREACH t IN ARRAY ARRAY['live_source_validation','live_publication_command','live_publication_claim','live_validation_report','live_coverage_acceptance','live_publication_result'] LOOP
  EXECUTE format('SELECT EXISTS(SELECT 1 FROM platform_content.%I)',t) INTO populated;
  IF populated THEN RAISE EXCEPTION 'retained G publication facts prevent downgrade'; END IF;
 END LOOP;
END $$;
DROP TRIGGER guard_g_release_atomic ON platform_content.live_publication;
DROP TABLE platform_content.live_publication_result;
DROP TABLE platform_content.live_coverage_acceptance;
DROP TABLE platform_content.live_validation_report;
DROP TABLE platform_content.live_publication_claim;
DROP TABLE platform_content.live_publication_command;
DROP TABLE platform_content.live_source_validation;
DROP FUNCTION platform_content.guard_g_source_validation();
DROP FUNCTION platform_content.guard_g_report();
DROP FUNCTION platform_content.guard_g_acceptance();
DROP FUNCTION platform_content.guard_g_release_atomic();
DROP FUNCTION platform_content.guard_g_command_result();
DROP FUNCTION platform_content.guard_g_publication_command();
