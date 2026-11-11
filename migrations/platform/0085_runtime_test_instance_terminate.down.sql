-- Policy history is immutable, so the grant is withdrawn by a forward policy version, not erased.
DO $revoke$
DECLARE admin_role uuid; actor uuid; version bigint;
BEGIN
    SELECT id INTO admin_role FROM platform_role.platform_roles WHERE code='installation_super_admin';
    IF admin_role IS NOT NULL AND EXISTS (SELECT 1 FROM platform_access.policy_revisions
        WHERE platform_role_id=admin_role AND resource_type='runtime_test_instance'
        AND valid_until_version IS NULL) THEN
        SELECT platform_user_id INTO actor FROM platform_role.platform_role_assignments
            WHERE role_id=admin_role AND status='active' ORDER BY created_at LIMIT 1;
        SELECT policy_version + 1 INTO version FROM platform_access.state WHERE singleton FOR UPDATE;
        IF actor IS NOT NULL THEN
            UPDATE platform_access.policy_revisions SET valid_until_version=version
                WHERE platform_role_id=admin_role AND resource_type='runtime_test_instance'
                AND valid_until_version IS NULL;
            UPDATE platform_access.state SET policy_version=version WHERE singleton;
            INSERT INTO platform_access.outbox (id,event_type,policy_version,actor_id,aggregate_id)
                VALUES (gen_random_uuid(),'policy_replaced',version,actor,admin_role);
        END IF;
    END IF;
END $revoke$;
ALTER TABLE platform_runtime.commands DROP CONSTRAINT IF EXISTS commands_kind_check;
ALTER TABLE platform_runtime.commands ADD CONSTRAINT commands_kind_check
    CHECK (kind IN ('deploy', 'start', 'task'));
