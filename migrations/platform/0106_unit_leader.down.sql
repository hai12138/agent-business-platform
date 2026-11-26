DROP TRIGGER IF EXISTS clear_leader_on_departure ON platform_identity.platform_users;
DROP FUNCTION IF EXISTS platform_organization.clear_leader_on_departure();
DROP TRIGGER IF EXISTS require_enabled_leader ON platform_organization.organization_units;
DROP FUNCTION IF EXISTS platform_organization.require_enabled_leader();
ALTER TABLE platform_organization.organization_units DROP COLUMN IF EXISTS leader_user_id;
