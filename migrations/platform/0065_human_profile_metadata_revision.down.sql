-- Operational downgrade cannot discard accepted profiles or revision evidence.
-- Run this entire migration in one transaction. Lock sources before history so
-- active cross-source transactions never enter a lock-wait cycle with downgrade.
-- An active writer means migration-busy (55P03), not permission to erase its work.
LOCK TABLE platform_identity.human_profiles,
    platform_organization.organizations,
    platform_organization.organization_units,
    platform_security_maintenance.revision_history IN ACCESS EXCLUSIVE MODE NOWAIT;
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_identity.human_profiles)
        OR EXISTS (SELECT FROM platform_security_maintenance.revision_history)
        OR EXISTS (SELECT FROM platform_organization.organizations WHERE revision <> 1)
        OR EXISTS (SELECT FROM platform_organization.organization_units WHERE revision <> 1) THEN
        RAISE EXCEPTION 'retained security maintenance history prevents downgrade'
            USING ERRCODE='23514';
    END IF;
END; $$;
DROP TRIGGER security_maintenance_capture ON platform_identity.human_profiles;
DROP TRIGGER security_maintenance_capture ON platform_organization.organizations;
DROP TRIGGER security_maintenance_capture ON platform_organization.organization_units;
DROP FUNCTION platform_security_maintenance.capture_revision() RESTRICT;
DROP TRIGGER security_maintenance_revision ON platform_organization.organizations;
DROP TRIGGER security_maintenance_revision ON platform_organization.organization_units;
DROP FUNCTION platform_security_maintenance.advance_metadata_revision() RESTRICT;
DROP TRIGGER security_maintenance_profile_guard ON platform_identity.human_profiles;
DROP TRIGGER access_lock_human_profiles ON platform_identity.human_profiles;
DROP FUNCTION platform_security_maintenance.guard_human_profile() RESTRICT;
DROP TABLE platform_identity.human_profiles RESTRICT;
DROP TABLE platform_security_maintenance.revision_history RESTRICT;
DROP FUNCTION platform_security_maintenance.guard_history_source() RESTRICT;
DROP FUNCTION platform_security_maintenance.reject_history_change() RESTRICT;
ALTER TABLE platform_organization.organizations DROP COLUMN revision RESTRICT;
ALTER TABLE platform_organization.organization_units DROP COLUMN revision RESTRICT;
DROP SCHEMA platform_security_maintenance RESTRICT;
