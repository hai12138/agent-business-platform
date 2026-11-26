-- B1: optional department leader; cleared automatically when the person leaves (disabled or deleted).
ALTER TABLE platform_organization.organization_units
    ADD COLUMN leader_user_id UUID NULL REFERENCES platform_identity.platform_users(id) ON DELETE SET NULL;

CREATE FUNCTION platform_organization.require_enabled_leader() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.leader_user_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_identity.platform_users WHERE id = NEW.leader_user_id AND status = 'enabled'
    ) THEN
        RAISE EXCEPTION 'unit leader must be an enabled person' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER require_enabled_leader
    BEFORE INSERT OR UPDATE OF leader_user_id ON platform_organization.organization_units
    FOR EACH ROW EXECUTE FUNCTION platform_organization.require_enabled_leader();

CREATE FUNCTION platform_organization.clear_leader_on_departure() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE platform_organization.organization_units SET leader_user_id = NULL WHERE leader_user_id = NEW.id;
    RETURN NEW;
END $$;

CREATE TRIGGER clear_leader_on_departure
    AFTER UPDATE OF status ON platform_identity.platform_users
    FOR EACH ROW WHEN (NEW.status IS DISTINCT FROM 'enabled')
    EXECUTE FUNCTION platform_organization.clear_leader_on_departure();
