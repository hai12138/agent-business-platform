DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.deletions) THEN
        RAISE EXCEPTION 'retained agent deletions' USING ERRCODE = '23514';
    END IF;
END; $$;
DROP TRIGGER agent_deleted_binding ON platform_channel_wechat.bindings;
DROP TRIGGER agent_deleted_enrollment ON platform_channel_wechat.enrollment_links;
DROP TRIGGER agent_deleted_channel ON platform_release.channel;
DROP TRIGGER agent_deleted_deployment ON platform_release.deployment;
DROP TRIGGER agent_deleted_runtime ON platform_agent.runtime_configurations;
DROP TRIGGER agent_deleted_versions ON platform_agent.versions;
DROP TRIGGER agent_deleted_revisions ON platform_agent.revisions;
DROP FUNCTION platform_agent.reject_deleted_current_agent();
DROP FUNCTION platform_agent.reject_deleted_agent();
DROP TABLE platform_agent.deletions;
