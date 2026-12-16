-- 删除智能体 (soft delete): an append-only marker. The agent row, its revisions, versions, events,
-- conversations, evidence and metering stay exactly as they are and stay readable; a deleted agent only
-- disappears from lists and can no longer gain anything new (revision, version, runtime configuration,
-- release deployment/channel, WeChat enrollment link, or become a WeChat binding's current agent).
CREATE TABLE platform_agent.deletions (
    agent_id uuid PRIMARY KEY REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    deleted_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER deletions_immutable BEFORE UPDATE OR DELETE ON platform_agent.deletions
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();

CREATE FUNCTION platform_agent.reject_deleted_agent() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.deletions WHERE agent_id = NEW.agent_id) THEN
        RAISE EXCEPTION 'agent deleted' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE FUNCTION platform_agent.reject_deleted_current_agent() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.current_agent_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM platform_agent.deletions WHERE agent_id = NEW.current_agent_id) THEN
        RAISE EXCEPTION 'agent deleted' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END; $$;

CREATE TRIGGER agent_deleted_revisions BEFORE INSERT ON platform_agent.revisions
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_agent();
CREATE TRIGGER agent_deleted_versions BEFORE INSERT ON platform_agent.versions
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_agent();
CREATE TRIGGER agent_deleted_runtime BEFORE INSERT ON platform_agent.runtime_configurations
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_agent();
CREATE TRIGGER agent_deleted_deployment BEFORE INSERT ON platform_release.deployment
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_agent();
CREATE TRIGGER agent_deleted_channel BEFORE INSERT ON platform_release.channel
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_agent();
CREATE TRIGGER agent_deleted_enrollment BEFORE INSERT ON platform_channel_wechat.enrollment_links
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_agent();
CREATE TRIGGER agent_deleted_binding BEFORE INSERT OR UPDATE OF current_agent_id ON platform_channel_wechat.bindings
    FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_deleted_current_agent();
