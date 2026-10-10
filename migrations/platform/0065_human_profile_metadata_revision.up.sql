-- Optional Human contact metadata; no identity, membership or permission backfill.
-- 0001/0002/0004/0019 are prerequisites. Existing public DTOs stay unchanged.
CREATE SCHEMA IF NOT EXISTS platform_security_maintenance;

ALTER TABLE platform_organization.organizations
    ADD COLUMN IF NOT EXISTS revision integer NOT NULL DEFAULT 1
        CHECK (revision BETWEEN 1 AND 1000000000);
ALTER TABLE platform_organization.organization_units
    ADD COLUMN IF NOT EXISTS revision integer NOT NULL DEFAULT 1
        CHECK (revision BETWEEN 1 AND 1000000000);

CREATE TABLE IF NOT EXISTS platform_identity.human_profiles (
    platform_user_id uuid PRIMARY KEY
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    revision integer NOT NULL DEFAULT 1 CHECK (revision BETWEEN 1 AND 1000000000),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 128
        AND name = btrim(name) AND name !~ '[\x01-\x1f\x7f]'),
    username text COLLATE "C" NOT NULL UNIQUE CHECK (length(username) BETWEEN 1 AND 128
        AND username = btrim(username) AND username !~ '[\x01-\x1f\x7f]'),
    phone text NOT NULL CHECK (phone ~ '^\+?[0-9]{7,15}$'),
    email text CHECK (email IS NULL OR (length(email) <= 254
        AND email ~ '^[^\s@]+@[^\s@.]+(\.[^\s@.]+)+$'
        AND email !~ '[\x01-\x1f\x7f]')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- No foreign key to live aggregates: an existing legal leaf-unit deletion must
-- not be blocked, and must not erase its safe revision evidence.
CREATE TABLE IF NOT EXISTS platform_security_maintenance.revision_history (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type text NOT NULL CHECK (
        aggregate_type IN ('human_profile', 'organization', 'organization_unit')),
    aggregate_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision BETWEEN 1 AND 1000000001),
    operation text NOT NULL CHECK (operation IN ('insert', 'update', 'delete')),
    changed_fields text[] NOT NULL CHECK (changed_fields <@ ARRAY[
        'name','username','phone','email','code','status',
        'organization_id','parent_id','sort_order']::text[]),
    actor_id uuid,
    actor_kind text NOT NULL CHECK (actor_kind IN ('human','service','unattributed')),
    trace_id uuid NOT NULL,
    transaction_id text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK ((actor_id IS NULL) = (actor_kind = 'unattributed')),
    UNIQUE (aggregate_type, aggregate_id, revision)
);

CREATE OR REPLACE FUNCTION platform_security_maintenance.guard_history_source()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF pg_trigger_depth() <> 2 OR NEW.transaction_id <> txid_current()::text THEN
        RAISE EXCEPTION 'revision history requires its source mutation' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER security_maintenance_history_source
BEFORE INSERT ON platform_security_maintenance.revision_history
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.guard_history_source();

CREATE OR REPLACE FUNCTION platform_security_maintenance.reject_history_change()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'security maintenance history is immutable' USING ERRCODE='P1004';
END; $$;
CREATE OR REPLACE TRIGGER security_maintenance_history_guard
BEFORE UPDATE OR DELETE ON platform_security_maintenance.revision_history
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.reject_history_change();
CREATE OR REPLACE TRIGGER security_maintenance_history_truncate
BEFORE TRUNCATE ON platform_security_maintenance.revision_history
FOR EACH STATEMENT EXECUTE FUNCTION platform_security_maintenance.reject_history_change();
CREATE OR REPLACE TRIGGER security_maintenance_profile_truncate
BEFORE TRUNCATE ON platform_identity.human_profiles
FOR EACH STATEMENT EXECUTE FUNCTION platform_security_maintenance.reject_history_change();

CREATE OR REPLACE FUNCTION platform_security_maintenance.advance_metadata_revision()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.revision <> 1 THEN
            RAISE EXCEPTION 'initial metadata revision must be one' USING ERRCODE='23514';
        END IF;
    ELSE
        IF NEW.revision IS DISTINCT FROM OLD.revision THEN
            RAISE EXCEPTION 'metadata revision is database managed' USING ERRCODE='23514';
        END IF;
        -- Every matching UPDATE, including a no-op, invalidates older drafts.
        NEW.revision := OLD.revision + 1;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER security_maintenance_revision
BEFORE INSERT OR UPDATE ON platform_organization.organizations
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.advance_metadata_revision();
CREATE OR REPLACE TRIGGER security_maintenance_revision
BEFORE INSERT OR UPDATE ON platform_organization.organization_units
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.advance_metadata_revision();

CREATE OR REPLACE FUNCTION platform_security_maintenance.guard_human_profile()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE human_status text;
BEGIN
    SELECT status INTO human_status FROM platform_identity.platform_users
        WHERE id = NEW.platform_user_id FOR UPDATE;
    IF human_status IS DISTINCT FROM 'enabled' THEN
        RAISE EXCEPTION 'profile requires an enabled Human' USING ERRCODE='23514';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.revision <> 1 THEN
            RAISE EXCEPTION 'initial profile revision must be one' USING ERRCODE='23514';
        END IF;
    ELSE
        IF NEW.platform_user_id IS DISTINCT FROM OLD.platform_user_id
            OR NEW.created_at IS DISTINCT FROM OLD.created_at
            OR NEW.revision IS DISTINCT FROM OLD.revision THEN
            RAISE EXCEPTION 'profile identity and revision are database managed'
                USING ERRCODE='23514';
        END IF;
        NEW.revision := OLD.revision + 1;
    END IF;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER access_lock_human_profiles
BEFORE INSERT OR UPDATE OR DELETE ON platform_identity.human_profiles
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE OR REPLACE TRIGGER security_maintenance_profile_guard
BEFORE INSERT OR UPDATE ON platform_identity.human_profiles
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.guard_human_profile();

CREATE OR REPLACE FUNCTION platform_security_maintenance.capture_revision()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    previous jsonb; current_row jsonb; identifier uuid; current_revision integer;
    fields text[]; changed text[]; actor uuid; actor_type text; trace uuid; txn text;
BEGIN
    previous := CASE WHEN TG_OP = 'INSERT' THEN '{}'::jsonb ELSE to_jsonb(OLD) END;
    current_row := CASE WHEN TG_OP = 'DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
    identifier := (current_row->>CASE WHEN TG_ARGV[0] = 'human_profile'
        THEN 'platform_user_id' ELSE 'id' END)::uuid;
    current_revision := (current_row->>'revision')::integer
        + CASE WHEN TG_OP = 'DELETE' THEN 1 ELSE 0 END;
    fields := CASE TG_ARGV[0]
        WHEN 'human_profile' THEN ARRAY['name','username','phone','email']
        WHEN 'organization' THEN ARRAY['name','code','status']
        ELSE ARRAY['organization_id','parent_id','name','code','status','sort_order'] END;
    SELECT COALESCE(array_agg(field ORDER BY field), ARRAY[]::text[]) INTO changed
        FROM unnest(fields) AS field
        WHERE TG_OP IN ('INSERT','DELETE')
            OR previous->field IS DISTINCT FROM current_row->field;
    actor := nullif(current_setting('abp.event_actor_id', true), '')::uuid;
    actor_type := CASE WHEN actor IS NULL THEN 'unattributed'
        ELSE nullif(current_setting('abp.event_actor_kind', true), '') END;
    trace := COALESCE(nullif(current_setting('abp.event_trace_id', true), '')::uuid,
        gen_random_uuid());
    txn := txid_current()::text;
    INSERT INTO platform_security_maintenance.revision_history
        (aggregate_type,aggregate_id,revision,operation,changed_fields,
         actor_id,actor_kind,trace_id,transaction_id)
    VALUES (TG_ARGV[0],identifier,current_revision,lower(TG_OP),changed,
        actor,actor_type,trace,txn);
    -- Existing org/unit s4_fact_outbox stays the sole producer for those rows.
    -- Human profiles have no generic 'id' and require this dedicated safe producer.
    IF TG_ARGV[0] = 'human_profile' THEN
        INSERT INTO platform_fact.outbox
            (aggregate_id,aggregate_type,operation,actor_id,actor_kind,trace_id,
             transaction_id,facts)
        VALUES (identifier,'human_profile',lower(TG_OP),actor,actor_type,trace,txn,
            jsonb_build_object('platform_user_id',identifier,'revision',current_revision,
                'changed_fields',to_jsonb(changed)));
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER security_maintenance_capture
AFTER INSERT OR UPDATE OR DELETE ON platform_identity.human_profiles
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.capture_revision('human_profile');
CREATE OR REPLACE TRIGGER security_maintenance_capture
AFTER INSERT OR UPDATE OR DELETE ON platform_organization.organizations
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.capture_revision('organization');
CREATE OR REPLACE TRIGGER security_maintenance_capture
AFTER INSERT OR UPDATE OR DELETE ON platform_organization.organization_units
FOR EACH ROW EXECUTE FUNCTION platform_security_maintenance.capture_revision('organization_unit');
