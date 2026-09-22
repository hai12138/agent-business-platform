CREATE SCHEMA platform_role;

CREATE TABLE platform_role.platform_roles (
    id uuid PRIMARY KEY,
    code varchar(128) NOT NULL UNIQUE CHECK (length(btrim(code)) > 0 AND code = btrim(code)),
    name varchar(200) NOT NULL CHECK (length(btrim(name)) > 0 AND name = btrim(name)),
    description varchar(2000) NOT NULL DEFAULT '',
    status text NOT NULL CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE platform_role.business_roles (
    id uuid PRIMARY KEY,
    code varchar(128) NOT NULL UNIQUE CHECK (length(btrim(code)) > 0 AND code = btrim(code)),
    name varchar(200) NOT NULL CHECK (length(btrim(name)) > 0 AND name = btrim(name)),
    description varchar(2000) NOT NULL DEFAULT '',
    status text NOT NULL CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE platform_role.platform_role_assignments (
    id uuid PRIMARY KEY,
    platform_user_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    role_id uuid NOT NULL REFERENCES platform_role.platform_roles(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    revoked_at timestamptz,
    CHECK ((status = 'active' AND revoked_at IS NULL)
        OR (status = 'disabled' AND revoked_at IS NOT NULL))
);
CREATE UNIQUE INDEX platform_role_assignment_active_unique
    ON platform_role.platform_role_assignments (platform_user_id, role_id) WHERE status = 'active';
CREATE INDEX platform_role_assignment_role ON platform_role.platform_role_assignments(role_id);

CREATE TABLE platform_role.business_role_assignments (
    id uuid PRIMARY KEY,
    platform_user_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    role_id uuid NOT NULL REFERENCES platform_role.business_roles(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    revoked_at timestamptz,
    CHECK ((status = 'active' AND revoked_at IS NULL)
        OR (status = 'disabled' AND revoked_at IS NOT NULL))
);
CREATE UNIQUE INDEX business_role_assignment_active_unique
    ON platform_role.business_role_assignments (platform_user_id, role_id) WHERE status = 'active';
CREATE INDEX business_role_assignment_role ON platform_role.business_role_assignments(role_id);

CREATE TABLE platform_role.outbox (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type text NOT NULL CHECK (aggregate_type IN (
        'platform_role', 'business_role', 'platform_role_assignment', 'business_role_assignment')),
    aggregate_id uuid NOT NULL,
    role_id uuid NOT NULL,
    platform_user_id uuid,
    event_type text NOT NULL CHECK (event_type IN ('created', 'lifecycle_changed', 'assigned', 'revoked')),
    status text NOT NULL CHECK (status IN ('active', 'disabled')),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- Ordinary deletion is prohibited, including unassigned roles; disable is the V1 removal path.
CREATE FUNCTION platform_role.prevent_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'role history cannot be deleted' USING ERRCODE = '23514';
END;
$$;
CREATE TRIGGER platform_roles_no_delete BEFORE DELETE ON platform_role.platform_roles
    FOR EACH ROW EXECUTE FUNCTION platform_role.prevent_delete();
CREATE TRIGGER business_roles_no_delete BEFORE DELETE ON platform_role.business_roles
    FOR EACH ROW EXECUTE FUNCTION platform_role.prevent_delete();
CREATE TRIGGER platform_assignments_no_delete BEFORE DELETE ON platform_role.platform_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_role.prevent_delete();
CREATE TRIGGER business_assignments_no_delete BEFORE DELETE ON platform_role.business_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_role.prevent_delete();

CREATE FUNCTION platform_role.guard_role() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'active' THEN
            RAISE EXCEPTION 'new role must be active' USING ERRCODE = '23514';
        END IF;
    ELSE
        IF (NEW.id, NEW.code, NEW.name, NEW.description, NEW.created_at)
            IS DISTINCT FROM (OLD.id, OLD.code, OLD.name, OLD.description, OLD.created_at) THEN
            RAISE EXCEPTION 'only role lifecycle may change' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER platform_roles_guard BEFORE INSERT OR UPDATE ON platform_role.platform_roles
    FOR EACH ROW EXECUTE FUNCTION platform_role.guard_role();
CREATE TRIGGER business_roles_guard BEFORE INSERT OR UPDATE ON platform_role.business_roles
    FOR EACH ROW EXECUTE FUNCTION platform_role.guard_role();

CREATE FUNCTION platform_role.guard_assignment() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    role_status text;
    user_status text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (NEW.id, NEW.platform_user_id, NEW.role_id, NEW.created_at)
            IS DISTINCT FROM (OLD.id, OLD.platform_user_id, OLD.role_id, OLD.created_at)
            OR OLD.status <> 'active' OR NEW.status <> 'disabled' THEN
            RAISE EXCEPTION 'assignment history is immutable; revoke or create a new assignment'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status <> 'active' THEN
        RAISE EXCEPTION 'new assignment must be active' USING ERRCODE = '23514';
    END IF;
    -- SHARE locks serialize eligibility against concurrent lifecycle UPDATEs, including S1-01.
    IF TG_TABLE_NAME = 'platform_role_assignments' THEN
        SELECT status INTO role_status FROM platform_role.platform_roles
            WHERE id = NEW.role_id FOR SHARE;
    ELSE
        SELECT status INTO role_status FROM platform_role.business_roles
            WHERE id = NEW.role_id FOR SHARE;
    END IF;
    IF role_status IS NULL THEN
        RAISE EXCEPTION 'role not found in catalog' USING ERRCODE = '23503';
    ELSIF role_status <> 'active' THEN
        RAISE EXCEPTION 'role disabled' USING ERRCODE = '23514';
    END IF;
    SELECT status INTO user_status FROM platform_identity.platform_users
        WHERE id = NEW.platform_user_id FOR SHARE;
    IF user_status IS NULL THEN
        RAISE EXCEPTION 'human platform user not found' USING ERRCODE = '23503';
    ELSIF user_status <> 'enabled' THEN
        RAISE EXCEPTION 'platform user disabled' USING ERRCODE = 'P1001';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER platform_assignments_guard BEFORE INSERT OR UPDATE
    ON platform_role.platform_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_role.guard_assignment();
CREATE TRIGGER business_assignments_guard BEFORE INSERT OR UPDATE
    ON platform_role.business_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_role.guard_assignment();

CREATE FUNCTION platform_role.record_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    event_name text;
    target_role uuid;
    target_user uuid;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF TG_ARGV[1] = 'role' THEN
        target_role := NEW.id;
        target_user := NULL;
        event_name := CASE WHEN TG_OP = 'INSERT' THEN 'created' ELSE 'lifecycle_changed' END;
    ELSE
        target_role := NEW.role_id;
        target_user := NEW.platform_user_id;
        event_name := CASE WHEN TG_OP = 'INSERT' THEN 'assigned' ELSE 'revoked' END;
    END IF;
    INSERT INTO platform_role.outbox
        (aggregate_type, aggregate_id, role_id, platform_user_id, event_type, status)
        VALUES (TG_ARGV[0], NEW.id, target_role, target_user, event_name, NEW.status);
    RETURN NEW;
END;
$$;
CREATE TRIGGER platform_role_event AFTER INSERT OR UPDATE ON platform_role.platform_roles
    FOR EACH ROW EXECUTE FUNCTION platform_role.record_change('platform_role', 'role');
CREATE TRIGGER business_role_event AFTER INSERT OR UPDATE ON platform_role.business_roles
    FOR EACH ROW EXECUTE FUNCTION platform_role.record_change('business_role', 'role');
CREATE TRIGGER platform_assignment_event AFTER INSERT OR UPDATE ON platform_role.platform_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_role.record_change('platform_role_assignment', 'assignment');
CREATE TRIGGER business_assignment_event AFTER INSERT OR UPDATE ON platform_role.business_role_assignments
    FOR EACH ROW EXECUTE FUNCTION platform_role.record_change('business_role_assignment', 'assignment');
