CREATE SCHEMA IF NOT EXISTS platform_organization;

CREATE TABLE platform_organization.organizations (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> ''),
    code TEXT NOT NULL UNIQUE CHECK (btrim(code) <> ''),
    status TEXT NOT NULL CHECK (status IN ('enabled', 'disabled', 'archived')),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE platform_organization.organization_units (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL
        REFERENCES platform_organization.organizations(id) ON DELETE RESTRICT,
    parent_id UUID NULL,
    name TEXT NOT NULL CHECK (btrim(name) <> ''),
    code TEXT NOT NULL CHECK (btrim(code) <> ''),
    status TEXT NOT NULL CHECK (status IN ('enabled', 'disabled', 'archived')),
    sort_order INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CHECK (parent_id IS NULL OR parent_id <> id),
    UNIQUE (organization_id, id),
    UNIQUE (organization_id, code),
    FOREIGN KEY (organization_id, parent_id)
        REFERENCES platform_organization.organization_units(organization_id, id)
        ON DELETE RESTRICT
);

CREATE INDEX organization_units_parent_idx
    ON platform_organization.organization_units(parent_id, sort_order, code);

CREATE FUNCTION platform_organization.reject_organization_unit_cycle()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.parent_id IS NULL THEN
        RETURN NEW;
    END IF;
    IF NEW.parent_id = NEW.id THEN
        RAISE EXCEPTION 'organization unit cannot parent itself'
            USING ERRCODE = '23514';
    END IF;
    IF EXISTS (
        WITH RECURSIVE descendants(id) AS (
            SELECT id
            FROM platform_organization.organization_units
            WHERE parent_id = NEW.id
            UNION ALL
            SELECT child.id
            FROM platform_organization.organization_units AS child
            JOIN descendants ON child.parent_id = descendants.id
        )
        SELECT 1 FROM descendants WHERE id = NEW.parent_id
    ) THEN
        RAISE EXCEPTION 'organization hierarchy cycle rejected'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER organization_units_reject_cycle
BEFORE INSERT OR UPDATE OF parent_id
ON platform_organization.organization_units
FOR EACH ROW
EXECUTE FUNCTION platform_organization.reject_organization_unit_cycle();

CREATE TABLE platform_organization.organization_memberships (
    id UUID PRIMARY KEY,
    platform_user_id UUID NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    organization_unit_id UUID NOT NULL
        REFERENCES platform_organization.organization_units(id) ON DELETE RESTRICT,
    membership_type TEXT NOT NULL CHECK (btrim(membership_type) <> ''),
    status TEXT NOT NULL CHECK (status IN ('active', 'inactive')),
    is_primary BOOLEAN NOT NULL,
    effective_from TIMESTAMPTZ NOT NULL,
    effective_to TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CHECK (effective_to IS NULL OR effective_to > effective_from)
);

CREATE UNIQUE INDEX organization_memberships_active_unit_uq
    ON platform_organization.organization_memberships(
        platform_user_id,
        organization_unit_id
    )
    WHERE status = 'active';

CREATE UNIQUE INDEX organization_memberships_active_primary_uq
    ON platform_organization.organization_memberships(platform_user_id)
    WHERE status = 'active' AND is_primary;

CREATE INDEX organization_memberships_unit_idx
    ON platform_organization.organization_memberships(organization_unit_id);

CREATE FUNCTION platform_organization.require_enabled_membership_target()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.status = 'active' AND NOT EXISTS (
        SELECT 1
        FROM platform_organization.organization_units AS unit
        JOIN platform_organization.organizations AS organization
            ON organization.id = unit.organization_id
        WHERE unit.id = NEW.organization_unit_id
          AND unit.status = 'enabled'
          AND organization.status = 'enabled'
    ) THEN
        RAISE EXCEPTION 'active membership requires enabled organization unit'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER organization_memberships_require_enabled_target
BEFORE INSERT OR UPDATE OF organization_unit_id, status
ON platform_organization.organization_memberships
FOR EACH ROW
EXECUTE FUNCTION platform_organization.require_enabled_membership_target();

CREATE TABLE platform_organization.external_organization_bindings (
    id UUID PRIMARY KEY,
    source TEXT NOT NULL CHECK (btrim(source) <> ''),
    external_id TEXT NOT NULL CHECK (btrim(external_id) <> ''),
    organization_id UUID NULL
        REFERENCES platform_organization.organizations(id) ON DELETE RESTRICT,
    organization_unit_id UUID NULL
        REFERENCES platform_organization.organization_units(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (source, external_id),
    CHECK (num_nonnulls(organization_id, organization_unit_id) = 1)
);
