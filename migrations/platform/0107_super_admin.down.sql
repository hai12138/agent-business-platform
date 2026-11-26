DROP TRIGGER IF EXISTS keep_super_admin_role ON platform_role.platform_role_assignments;
DROP TRIGGER IF EXISTS keep_super_admin_user ON platform_identity.platform_users;
DROP FUNCTION IF EXISTS platform_access.keep_super_admin_account();
DROP TABLE IF EXISTS platform_access.super_admin;
DROP FUNCTION IF EXISTS platform_access.super_admin_immutable();
