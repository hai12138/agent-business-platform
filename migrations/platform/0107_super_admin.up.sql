-- B2: the unique, immutable super administrator account (account type persisted; administrators are
-- derived from the installation_super_admin role, everyone else is an ordinary user).
CREATE TABLE platform_access.super_admin (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    platform_user_id uuid NOT NULL UNIQUE REFERENCES platform_identity.platform_users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION platform_access.super_admin_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'the super administrator cannot be changed or removed' USING ERRCODE = 'P1005';
END $$;

CREATE TRIGGER super_admin_immutable BEFORE UPDATE OR DELETE ON platform_access.super_admin
    FOR EACH ROW EXECUTE FUNCTION platform_access.super_admin_immutable();
CREATE TRIGGER super_admin_no_truncate BEFORE TRUNCATE ON platform_access.super_admin
    FOR EACH STATEMENT EXECUTE FUNCTION platform_access.super_admin_immutable();

CREATE FUNCTION platform_access.keep_super_admin_account() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'platform_users' THEN
        IF NEW.status IS DISTINCT FROM 'enabled' AND EXISTS (
            SELECT 1 FROM platform_access.super_admin WHERE platform_user_id = OLD.id) THEN
            RAISE EXCEPTION 'the super administrator cannot be disabled or deleted' USING ERRCODE = 'P1005';
        END IF;
    ELSIF NEW.status IS DISTINCT FROM 'active' AND EXISTS (
        SELECT 1 FROM platform_access.super_admin s
        JOIN platform_role.platform_roles r ON r.id = OLD.role_id AND r.code = 'installation_super_admin'
        WHERE s.platform_user_id = OLD.platform_user_id) THEN
        RAISE EXCEPTION 'the super administrator keeps the administrator role' USING ERRCODE = 'P1005';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER keep_super_admin_user BEFORE UPDATE OF status ON platform_identity.platform_users
    FOR EACH ROW EXECUTE FUNCTION platform_access.keep_super_admin_account();
CREATE TRIGGER keep_super_admin_role BEFORE UPDATE OF status ON platform_role.platform_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_access.keep_super_admin_account();
