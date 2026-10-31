-- Operational rollback disables composition and retains all facts; this is empty-only teardown.
LOCK TABLE platform_content.live_qualification, platform_content.live_qualification_revocation,
  platform_content.live_processing_admission, platform_content.live_operation,
  platform_content.live_operation_result, platform_content.live_engine_mapping,
  platform_content.live_completion, platform_content.live_publication, platform_content.live_command,
  platform_content.live_command_claim, platform_content.live_command_result IN ACCESS EXCLUSIVE MODE;
DO $$ DECLARE t text; populated boolean; BEGIN
    FOREACH t IN ARRAY ARRAY['live_qualification','live_qualification_revocation','live_processing_admission',
       'live_operation','live_operation_result','live_engine_mapping','live_completion','live_publication',
       'live_command','live_command_claim','live_command_result'] LOOP
        EXECUTE format('SELECT EXISTS(SELECT 1 FROM platform_content.%I)',t) INTO populated;
        IF populated THEN RAISE EXCEPTION 'retained live rc2 evidence prevents downgrade'; END IF;
    END LOOP;
END $$;
DROP TABLE platform_content.live_command_result;
DROP TABLE platform_content.live_command_claim;
DROP TABLE platform_content.live_command;
DROP FUNCTION platform_content.guard_live_command_result();
DROP FUNCTION platform_content.guard_live_command();
DROP TABLE platform_content.live_publication;
DROP TABLE platform_content.live_completion;
DROP TABLE platform_content.live_engine_mapping;
DROP TABLE platform_content.live_operation_result;
DROP TABLE platform_content.live_operation;
DROP TABLE platform_content.live_processing_admission;
DROP TABLE platform_content.live_qualification_revocation;
DROP TABLE platform_content.live_qualification;
DROP FUNCTION platform_content.guard_live_publication();
DROP FUNCTION platform_content.guard_live_completion();
DROP FUNCTION platform_content.guard_live_mapping();
DROP FUNCTION platform_content.guard_live_result();
DROP FUNCTION platform_content.guard_live_operation();
DROP FUNCTION platform_content.guard_live_admission();
DROP FUNCTION platform_content.guard_live_qualification();
