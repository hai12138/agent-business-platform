-- Disposable empty fixtures only: never remove activation or initialization history.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_access.installation_admin_activation)
        OR EXISTS (SELECT 1 FROM platform_access.default_admin_setup)
    THEN RAISE EXCEPTION 'installation admin history retained' USING ERRCODE='23514'; END IF;
END; $$;
DO $$ DECLARE target text; BEGIN
    FOREACH target IN ARRAY ARRAY['platform_identity.platform_users','platform_identity.identity_providers',
        'platform_identity.identity_bindings','platform_role.platform_roles','platform_role.platform_role_assignments',
        'platform_access.policy_revisions','platform_access.installation_admin_activation'] LOOP
        EXECUTE format('DROP TRIGGER keep_installation_admin ON %s',target);
    END LOOP;
END; $$;
DROP TABLE platform_access.default_admin_setup;
DROP TABLE platform_access.installation_admin_activation;
DROP FUNCTION platform_access.guard_default_admin_setup();
DROP FUNCTION platform_access.preserve_installation_admin();
