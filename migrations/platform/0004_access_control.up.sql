CREATE SCHEMA platform_access;

CREATE TABLE platform_access.state (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    policy_version BIGINT NOT NULL DEFAULT 0 CHECK (policy_version >= 0),
    initialized BOOLEAN NOT NULL DEFAULT false,
    environment TEXT NOT NULL DEFAULT 'default' CHECK (btrim(environment) <> ''),
    trusted_issuer TEXT,
    CHECK (NOT initialized OR (trusted_issuer IS NOT NULL AND btrim(trusted_issuer) <> ''))
);
INSERT INTO platform_access.state DEFAULT VALUES;

CREATE TABLE platform_access.policy_revisions (
    id UUID PRIMARY KEY,
    domain TEXT NOT NULL CHECK (domain IN ('platform', 'business')),
    platform_role_id UUID REFERENCES platform_role.platform_roles(id) ON DELETE RESTRICT,
    business_role_id UUID REFERENCES platform_role.business_roles(id) ON DELETE RESTRICT,
    action TEXT NOT NULL CHECK (btrim(action) <> ''),
    resource_type TEXT NOT NULL CHECK (btrim(resource_type) <> ''),
    effect TEXT NOT NULL CHECK (effect IN ('allow', 'deny')),
    data_scope TEXT NOT NULL CHECK (data_scope IN
        ('all', 'organization', 'organization_unit', 'organization_subtree',
         'self_owned', 'explicit_resources')),
    resource_ids UUID[] NOT NULL DEFAULT '{}',
    environment TEXT NOT NULL CHECK (btrim(environment) <> ''),
    business_id UUID,
    business_version_id UUID,
    valid_from_version BIGINT NOT NULL CHECK (valid_from_version > 0),
    valid_until_version BIGINT CHECK (valid_until_version > valid_from_version),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK ((domain = 'platform' AND platform_role_id IS NOT NULL
            AND business_role_id IS NULL AND business_id IS NULL AND business_version_id IS NULL)
        OR (domain = 'business' AND platform_role_id IS NULL AND business_role_id IS NOT NULL
            AND business_id IS NOT NULL AND business_version_id IS NOT NULL)),
    CHECK ((data_scope = 'explicit_resources' AND cardinality(resource_ids) > 0)
        OR (data_scope <> 'explicit_resources' AND cardinality(resource_ids) = 0))
);
CREATE INDEX current_policy_idx ON platform_access.policy_revisions(domain)
    WHERE valid_until_version IS NULL;

CREATE TABLE platform_access.outbox (
    id UUID PRIMARY KEY,
    event_type TEXT NOT NULL,
    policy_version BIGINT NOT NULL,
    actor_id UUID NOT NULL,
    aggregate_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE platform_access.service_identity_bindings (
    id UUID PRIMARY KEY,
    service_identity_id UUID NOT NULL REFERENCES platform_identity.service_identities(id) ON DELETE RESTRICT,
    identity_provider_id UUID NOT NULL REFERENCES platform_identity.identity_providers(id) ON DELETE RESTRICT,
    subject TEXT NOT NULL CHECK (btrim(subject) <> ''),
    status TEXT NOT NULL CHECK (status IN ('enabled', 'unbound')),
    created_at TIMESTAMPTZ NOT NULL,
    unbound_at TIMESTAMPTZ,
    CHECK ((status = 'enabled' AND unbound_at IS NULL) OR (status = 'unbound' AND unbound_at IS NOT NULL))
);
CREATE UNIQUE INDEX service_binding_active_unique ON platform_access.service_identity_bindings
    (identity_provider_id, subject) WHERE status = 'enabled';

CREATE TABLE platform_access.service_role_assignments (
    id UUID PRIMARY KEY,
    service_identity_id UUID NOT NULL REFERENCES platform_identity.service_identities(id) ON DELETE RESTRICT,
    role_id UUID NOT NULL REFERENCES platform_role.business_roles(id) ON DELETE RESTRICT,
    status TEXT NOT NULL CHECK (status IN ('active', 'disabled')),
    created_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CHECK ((status = 'active' AND revoked_at IS NULL) OR (status = 'disabled' AND revoked_at IS NOT NULL))
);
CREATE UNIQUE INDEX service_assignment_active_unique ON platform_access.service_role_assignments
    (service_identity_id, role_id) WHERE status = 'active';

CREATE TABLE platform_access.decision_audit (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id UUID NOT NULL,
    subject_type TEXT NOT NULL CHECK (subject_type IN ('human', 'service')),
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id UUID,
    decision TEXT NOT NULL CHECK (decision IN ('allow', 'deny')),
    decision_code TEXT NOT NULL,
    policy_version BIGINT NOT NULL,
    trace_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL
);

CREATE TABLE platform_access.admin_actions (
    resource_type TEXT NOT NULL, action TEXT NOT NULL, PRIMARY KEY (resource_type, action)
);
INSERT INTO platform_access.admin_actions(resource_type, action) VALUES
    ('platform_user', 'read'),
    ('platform_user', 'create'),
    ('platform_user', 'update'),
    ('identity_provider', 'read'),
    ('identity_provider', 'create'),
    ('identity_provider', 'update'),
    ('identity_binding', 'read'),
    ('identity_binding', 'create'),
    ('identity_binding', 'delete'),
    ('service_identity', 'read'),
    ('service_identity', 'create'),
    ('service_identity', 'update'),
    ('service_identity_binding', 'read'),
    ('service_identity_binding', 'create'),
    ('service_identity_binding', 'delete'),
    ('organization', 'read'),
    ('organization', 'create'),
    ('organization', 'update'),
    ('organization_unit', 'read'),
    ('organization_unit', 'create'),
    ('organization_unit', 'update'),
    ('organization_unit', 'delete'),
    ('organization_membership', 'read'),
    ('organization_membership', 'create'),
    ('organization_membership', 'update'),
    ('external_organization_binding', 'read'),
    ('external_organization_binding', 'create'),
    ('platform_role', 'read'),
    ('platform_role', 'create'),
    ('platform_role', 'update'),
    ('platform_role', 'delete'),
    ('business_role', 'read'),
    ('business_role', 'create'),
    ('business_role', 'update'),
    ('business_role', 'delete'),
    ('platform_role_assignment', 'read'),
    ('platform_role_assignment', 'assign'),
    ('platform_role_assignment', 'revoke'),
    ('business_role_assignment', 'read'),
    ('business_role_assignment', 'assign'),
    ('business_role_assignment', 'revoke'),
    ('service_role_assignment', 'read'),
    ('service_role_assignment', 'assign'),
    ('service_role_assignment', 'revoke'),
    ('permission_policy', 'read'),
    ('permission_policy', 'update');

CREATE FUNCTION platform_access.lock_security_state() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    PERFORM singleton FROM platform_access.state WHERE singleton FOR UPDATE;
    RETURN NULL;
END;
$$;

CREATE FUNCTION platform_access.preserve_administrator() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT initialized FROM platform_access.state WHERE singleton) AND NOT EXISTS (
        SELECT 1 FROM platform_identity.platform_users u WHERE u.status = 'enabled'
        AND EXISTS (
            SELECT 1 FROM platform_identity.identity_bindings b
            JOIN platform_identity.identity_providers ip ON ip.id = b.identity_provider_id
            WHERE b.platform_user_id = u.id AND b.status = 'enabled' AND ip.status = 'enabled'
            AND ip.issuer = (SELECT trusted_issuer FROM platform_access.state WHERE singleton)
        )
        AND NOT EXISTS (
            SELECT 1 FROM platform_access.admin_actions required WHERE NOT EXISTS (
                SELECT 1 FROM platform_access.policy_revisions p
                JOIN platform_role.platform_role_assignments a ON a.role_id = p.platform_role_id
                JOIN platform_role.platform_roles r ON r.id = a.role_id
                WHERE a.platform_user_id = u.id AND a.status = 'active' AND a.revoked_at IS NULL
                AND r.status = 'active' AND p.domain = 'platform'
                AND p.valid_until_version IS NULL AND p.effect = 'allow' AND p.data_scope = 'all'
                AND p.resource_type = required.resource_type AND p.action = required.action
                AND p.environment = (SELECT environment FROM platform_access.state WHERE singleton)
            )
        )
        AND NOT EXISTS (
            SELECT 1 FROM platform_access.policy_revisions p
            JOIN platform_role.platform_role_assignments a ON a.role_id = p.platform_role_id
            JOIN platform_role.platform_roles r ON r.id = a.role_id
            JOIN platform_access.admin_actions required
                ON required.resource_type = p.resource_type AND required.action = p.action
            WHERE a.platform_user_id = u.id AND a.status = 'active' AND a.revoked_at IS NULL
            AND r.status = 'active' AND p.domain = 'platform' AND p.effect = 'deny'
            AND p.valid_until_version IS NULL
            AND p.environment = (SELECT environment FROM platform_access.state WHERE singleton)
        )
    ) THEN
        RAISE EXCEPTION 'last access administrator must be retained' USING ERRCODE = 'P1002';
    END IF;
    RETURN NULL;
END;
$$;

CREATE TRIGGER access_lock_platform_users BEFORE INSERT OR UPDATE OR DELETE ON platform_identity.platform_users
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE CONSTRAINT TRIGGER access_keep_platform_users AFTER INSERT OR UPDATE OR DELETE ON platform_identity.platform_users
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_access.preserve_administrator();

CREATE TRIGGER access_lock_identity_providers BEFORE INSERT OR UPDATE OR DELETE ON platform_identity.identity_providers
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE CONSTRAINT TRIGGER access_keep_identity_providers AFTER INSERT OR UPDATE OR DELETE ON platform_identity.identity_providers
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_access.preserve_administrator();

CREATE TRIGGER access_lock_identity_bindings BEFORE INSERT OR UPDATE OR DELETE ON platform_identity.identity_bindings
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE CONSTRAINT TRIGGER access_keep_identity_bindings AFTER INSERT OR UPDATE OR DELETE ON platform_identity.identity_bindings
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_access.preserve_administrator();

CREATE TRIGGER access_lock_platform_roles BEFORE INSERT OR UPDATE OR DELETE ON platform_role.platform_roles
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE CONSTRAINT TRIGGER access_keep_platform_roles AFTER INSERT OR UPDATE OR DELETE ON platform_role.platform_roles
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_access.preserve_administrator();

CREATE TRIGGER access_lock_platform_role_assignments BEFORE INSERT OR UPDATE OR DELETE ON platform_role.platform_role_assignments
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE CONSTRAINT TRIGGER access_keep_platform_role_assignments AFTER INSERT OR UPDATE OR DELETE ON platform_role.platform_role_assignments
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_access.preserve_administrator();

CREATE TRIGGER access_lock_policy_revisions BEFORE INSERT OR UPDATE OR DELETE ON platform_access.policy_revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.lock_security_state();
CREATE CONSTRAINT TRIGGER access_keep_policy_revisions AFTER INSERT OR UPDATE OR DELETE ON platform_access.policy_revisions
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_access.preserve_administrator();

CREATE FUNCTION platform_access.reject_cross_kind_binding() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'enabled' THEN
        IF TG_TABLE_SCHEMA = 'platform_identity' AND EXISTS (
            SELECT 1 FROM platform_access.service_identity_bindings
            WHERE identity_provider_id = NEW.identity_provider_id AND subject = NEW.subject
              AND status = 'enabled'
        ) THEN
            RAISE EXCEPTION 'external subject already has a service binding' USING ERRCODE = '23505';
        ELSIF TG_TABLE_SCHEMA = 'platform_access' AND EXISTS (
            SELECT 1 FROM platform_identity.identity_bindings
            WHERE identity_provider_id = NEW.identity_provider_id AND subject = NEW.subject
              AND status = 'enabled'
        ) THEN
            RAISE EXCEPTION 'external subject already has a human binding' USING ERRCODE = '23505';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER access_cross_kind BEFORE INSERT OR UPDATE ON platform_identity.identity_bindings
FOR EACH ROW EXECUTE FUNCTION platform_access.reject_cross_kind_binding();
CREATE TRIGGER access_cross_kind BEFORE INSERT OR UPDATE ON platform_access.service_identity_bindings
FOR EACH ROW EXECUTE FUNCTION platform_access.reject_cross_kind_binding();
CREATE TRIGGER access_lock_service_bindings BEFORE INSERT OR UPDATE OR DELETE
ON platform_access.service_identity_bindings FOR EACH STATEMENT
EXECUTE FUNCTION platform_access.lock_security_state();
CREATE TRIGGER access_lock_service_assignments BEFORE INSERT OR UPDATE OR DELETE
ON platform_access.service_role_assignments FOR EACH STATEMENT
EXECUTE FUNCTION platform_access.lock_security_state();

CREATE FUNCTION platform_access.protect_state() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' OR
       (OLD.initialized AND (NOT NEW.initialized OR NEW.environment <> OLD.environment
           OR NEW.trusted_issuer IS DISTINCT FROM OLD.trusted_issuer)) OR
       NEW.policy_version < OLD.policy_version THEN
        RAISE EXCEPTION 'security initialization is irreversible' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER protect_state BEFORE UPDATE OR DELETE ON platform_access.state
FOR EACH ROW EXECUTE FUNCTION platform_access.protect_state();

CREATE FUNCTION platform_access.protect_policy_history() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'policy history cannot be deleted' USING ERRCODE = '23514';
    END IF;
    IF (to_jsonb(NEW) - 'valid_until_version') IS DISTINCT FROM
       (to_jsonb(OLD) - 'valid_until_version') OR OLD.valid_until_version IS NOT NULL
       OR NEW.valid_until_version IS NULL THEN
        RAISE EXCEPTION 'policy revision is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER protect_policy_history BEFORE UPDATE OR DELETE ON platform_access.policy_revisions
FOR EACH ROW EXECUTE FUNCTION platform_access.protect_policy_history();

CREATE FUNCTION platform_access.protect_evidence() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'security evidence is append-only' USING ERRCODE = '23514';
END;
$$;
CREATE TRIGGER protect_evidence BEFORE UPDATE OR DELETE ON platform_access.decision_audit
FOR EACH ROW EXECUTE FUNCTION platform_access.protect_evidence();
CREATE TRIGGER protect_evidence BEFORE UPDATE OR DELETE ON platform_access.outbox
FOR EACH ROW EXECUTE FUNCTION platform_access.protect_evidence();
