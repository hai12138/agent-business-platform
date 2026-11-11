-- CR-PLATFORM-SIMPLIFY-001 5e: terminate stuck TEST instances.
-- Adds the command kind and grants platform runtime_test_instance/terminate to the existing
-- installation_super_admin role with the same versioned policy replacement the application uses.
ALTER TABLE platform_runtime.commands DROP CONSTRAINT IF EXISTS commands_kind_check;
ALTER TABLE platform_runtime.commands ADD CONSTRAINT commands_kind_check
    CHECK (kind IN ('deploy', 'start', 'task', 'terminate'));
DO $grant$
DECLARE admin_role uuid; actor uuid; version bigint;
BEGIN
    SELECT id INTO admin_role FROM platform_role.platform_roles WHERE code='installation_super_admin';
    IF admin_role IS NULL OR EXISTS (SELECT 1 FROM platform_access.policy_revisions
        WHERE platform_role_id=admin_role AND resource_type='runtime_test_instance'
        AND valid_until_version IS NULL) THEN
        RETURN;
    END IF;
    SELECT platform_user_id INTO actor FROM platform_role.platform_role_assignments
        WHERE role_id=admin_role AND status='active' ORDER BY created_at LIMIT 1;
    SELECT policy_version INTO version FROM platform_access.state WHERE singleton FOR UPDATE;
    IF actor IS NULL OR version IS NULL THEN RETURN; END IF;
    version := version + 1;
    CREATE TEMP TABLE _admin_policies ON COMMIT DROP AS
        SELECT * FROM platform_access.policy_revisions
        WHERE platform_role_id=admin_role AND valid_until_version IS NULL;
    UPDATE platform_access.policy_revisions SET valid_until_version=version
        WHERE platform_role_id=admin_role AND valid_until_version IS NULL;
    INSERT INTO platform_access.policy_revisions
        (id,domain,platform_role_id,business_role_id,action,resource_type,effect,data_scope,
         resource_ids,environment,business_id,business_version_id,created_at,valid_from_version)
        SELECT gen_random_uuid(),domain,platform_role_id,business_role_id,action,resource_type,
               effect,data_scope,resource_ids,environment,business_id,business_version_id,
               created_at,version
        FROM _admin_policies;
    INSERT INTO platform_access.policy_revisions
        (id,domain,platform_role_id,action,resource_type,effect,data_scope,resource_ids,
         environment,valid_from_version)
        SELECT gen_random_uuid(),'platform',admin_role,'terminate','runtime_test_instance','allow',
               'all','{}',environment,version
        FROM (SELECT DISTINCT environment FROM _admin_policies) e;
    UPDATE platform_access.state SET policy_version=version WHERE singleton;
    INSERT INTO platform_access.outbox (id,event_type,policy_version,actor_id,aggregate_id)
        VALUES (gen_random_uuid(),'policy_replaced',version,actor,admin_role);
END $grant$;
