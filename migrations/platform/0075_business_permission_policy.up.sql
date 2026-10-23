-- CR-K01-BPP-001: additive definitions only; no grants, receipts or startup activation.
CREATE SCHEMA platform_business_policy;
CREATE TABLE platform_business_policy.heads (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    current_version integer NOT NULL DEFAULT 1 CHECK (current_version > 0),
    enabled boolean NOT NULL DEFAULT false,
    etag bigint NOT NULL DEFAULT 1 CHECK (etag > 0),
    UNIQUE (id, business_id)
);
CREATE TABLE platform_business_policy.versions (
    policy_id uuid NOT NULL,
    business_id uuid NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    definition jsonb NOT NULL CHECK (jsonb_typeof(definition) = 'object'
        AND definition ? 'any_of_roles' AND jsonb_typeof(definition->'any_of_roles') = 'array'
        AND jsonb_array_length(definition->'any_of_roles') BETWEEN 1 AND 100),
    created_by uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(created_at)),
    PRIMARY KEY (policy_id, version), UNIQUE (policy_id, business_id, version),
    FOREIGN KEY (policy_id, business_id) REFERENCES platform_business_policy.heads(id, business_id)
);
ALTER TABLE platform_business_policy.heads ADD CONSTRAINT current_definition
    FOREIGN KEY (id, business_id, current_version)
    REFERENCES platform_business_policy.versions(policy_id, business_id, version)
    DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE platform_business_policy.role_dependencies (
    policy_id uuid NOT NULL, business_id uuid NOT NULL, version integer NOT NULL,
    role_id uuid NOT NULL REFERENCES platform_role.business_roles(id) ON DELETE RESTRICT,
    role_version text NOT NULL CHECK (length(role_version) BETWEEN 1 AND 200
        AND role_version = btrim(role_version)),
    PRIMARY KEY (policy_id, version, role_id),
    FOREIGN KEY (policy_id, business_id, version)
        REFERENCES platform_business_policy.versions(policy_id, business_id, version)
);
CREATE FUNCTION platform_business_policy.head_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF (NEW.current_version, NEW.enabled, NEW.etag) IS DISTINCT FROM (1, false, 1::bigint) THEN
            RAISE EXCEPTION 'new policy must be disabled version one' USING ERRCODE='23514';
        END IF;
    ELSIF (NEW.id, NEW.business_id) IS DISTINCT FROM (OLD.id, OLD.business_id)
        OR NEW.etag <> OLD.etag + 1
        OR NOT ((NEW.current_version = OLD.current_version + 1 AND NEW.enabled = OLD.enabled)
            OR (NEW.current_version = OLD.current_version AND NEW.enabled <> OLD.enabled)) THEN
        RAISE EXCEPTION 'invalid policy head transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER head_guard BEFORE INSERT OR UPDATE ON platform_business_policy.heads
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.head_guard();
CREATE FUNCTION platform_business_policy.append_definition() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE current_number integer;
BEGIN
    SELECT current_version INTO current_number FROM platform_business_policy.heads
        WHERE id=NEW.policy_id AND business_id=NEW.business_id FOR UPDATE;
    IF current_number IS NULL OR NOT (NEW.version = current_number + 1
        OR (NEW.version = 1 AND current_number = 1))
        OR (NEW.version > 1 AND NOT EXISTS (SELECT FROM platform_business_policy.versions
            WHERE policy_id=NEW.policy_id AND version=NEW.version-1)) THEN
        RAISE EXCEPTION 'policy version must append to its parent' USING ERRCODE='23514';
    END IF;
    INSERT INTO platform_business_policy.role_dependencies
        SELECT NEW.policy_id, NEW.business_id, NEW.version, (r->>'resource_id')::uuid, r->>'version'
        FROM jsonb_array_elements(NEW.definition->'any_of_roles') r;
    RETURN NEW;
END; $$;
CREATE TRIGGER append_definition AFTER INSERT ON platform_business_policy.versions
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.append_definition();
CREATE FUNCTION platform_business_policy.dependency_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM platform_business_policy.versions v,
        jsonb_array_elements(v.definition->'any_of_roles') r
        WHERE (v.policy_id,v.business_id,v.version)=(NEW.policy_id,NEW.business_id,NEW.version)
        AND (r->>'resource_id')::uuid=NEW.role_id AND r->>'version'=NEW.role_version) THEN
        RAISE EXCEPTION 'dependency must match retained definition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER dependency_guard BEFORE INSERT ON platform_business_policy.role_dependencies
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.dependency_guard();
CREATE FUNCTION platform_business_policy.head_advanced() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM platform_business_policy.heads
        WHERE id=NEW.policy_id AND business_id=NEW.business_id AND current_version>=NEW.version) THEN
        RAISE EXCEPTION 'appended definition requires head advancement' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END; $$;
CREATE CONSTRAINT TRIGGER head_advanced AFTER INSERT ON platform_business_policy.versions
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION platform_business_policy.head_advanced();
CREATE FUNCTION platform_business_policy.reject_history_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'policy history cannot be changed' USING ERRCODE='23514';
END; $$;
CREATE TRIGGER retain_head BEFORE DELETE ON platform_business_policy.heads
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.reject_history_change();
CREATE TRIGGER retain_versions BEFORE UPDATE OR DELETE ON platform_business_policy.versions
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.reject_history_change();
CREATE TRIGGER retain_dependencies BEFORE UPDATE OR DELETE ON platform_business_policy.role_dependencies
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.reject_history_change();
CREATE TRIGGER retain_head_truncate BEFORE TRUNCATE ON platform_business_policy.heads
    FOR EACH STATEMENT EXECUTE FUNCTION platform_business_policy.reject_history_change();
CREATE TRIGGER retain_versions_truncate BEFORE TRUNCATE ON platform_business_policy.versions
    FOR EACH STATEMENT EXECUTE FUNCTION platform_business_policy.reject_history_change();
CREATE TRIGGER retain_dependencies_truncate BEFORE TRUNCATE ON platform_business_policy.role_dependencies
    FOR EACH STATEMENT EXECUTE FUNCTION platform_business_policy.reject_history_change();
