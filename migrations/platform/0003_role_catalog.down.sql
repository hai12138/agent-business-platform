-- Destructive reset for isolated tests only. Production rollback retains roles/history/outbox.
-- RESTRICT each drop: unknown future dependencies must block, never cascade to other schemas.
DROP TABLE IF EXISTS platform_role.platform_role_assignments;
DROP TABLE IF EXISTS platform_role.business_role_assignments;
DROP TABLE IF EXISTS platform_role.platform_roles;
DROP TABLE IF EXISTS platform_role.business_roles;
DROP TABLE IF EXISTS platform_role.outbox;
DROP FUNCTION IF EXISTS platform_role.record_change();
DROP FUNCTION IF EXISTS platform_role.guard_assignment();
DROP FUNCTION IF EXISTS platform_role.guard_role();
DROP FUNCTION IF EXISTS platform_role.prevent_delete();
DROP SCHEMA IF EXISTS platform_role;
