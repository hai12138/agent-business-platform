-- Explicit V1 admin rollout only. No grants, account creation, password or automatic startup.
CREATE TABLE platform_access.installation_admin_activation (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    initial_user_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
    initial_role_id uuid NOT NULL REFERENCES platform_role.platform_roles(id),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_activation BEFORE UPDATE OR DELETE ON platform_access.installation_admin_activation
FOR EACH ROW EXECUTE FUNCTION platform_access.protect_evidence();
CREATE TRIGGER activation_no_truncate BEFORE TRUNCATE ON platform_access.installation_admin_activation
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.protect_evidence();

CREATE TABLE platform_access.default_admin_setup (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    id uuid NOT NULL UNIQUE,
    issuer text NOT NULL,
    environment text NOT NULL,
    username text NOT NULL CHECK (username='admin'),
    external_subject text,
    platform_user_id uuid REFERENCES platform_identity.platform_users(id),
    stage text NOT NULL CHECK (stage IN ('reserved','identity_created','complete')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK ((stage='reserved' AND external_subject IS NULL AND platform_user_id IS NULL)
       OR (stage='identity_created' AND external_subject IS NOT NULL AND platform_user_id IS NULL)
       OR (stage='complete' AND external_subject IS NOT NULL AND platform_user_id IS NOT NULL))
);
CREATE FUNCTION platform_access.guard_default_admin_setup() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR OLD.stage='complete'
       OR (NEW.id,NEW.issuer,NEW.environment,NEW.username,NEW.created_at)
          IS DISTINCT FROM (OLD.id,OLD.issuer,OLD.environment,OLD.username,OLD.created_at)
       OR NOT ((OLD.stage='reserved' AND NEW.stage='identity_created')
           OR (OLD.stage='identity_created' AND NEW.stage='complete'))
       OR (OLD.external_subject IS NOT NULL AND NEW.external_subject IS DISTINCT FROM OLD.external_subject)
    THEN RAISE EXCEPTION 'default admin setup is immutable or out of order' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER guard_setup BEFORE UPDATE OR DELETE ON platform_access.default_admin_setup
FOR EACH ROW EXECUTE FUNCTION platform_access.guard_default_admin_setup();
CREATE TRIGGER setup_no_truncate BEFORE TRUNCATE ON platform_access.default_admin_setup
FOR EACH STATEMENT EXECUTE FUNCTION platform_access.protect_evidence();

CREATE FUNCTION platform_access.preserve_installation_admin() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_access.installation_admin_activation) AND NOT EXISTS (
        SELECT 1 FROM platform_identity.platform_users u WHERE u.status='enabled'
        AND EXISTS (SELECT 1 FROM platform_identity.identity_bindings b
            JOIN platform_identity.identity_providers ip ON ip.id=b.identity_provider_id
            WHERE b.platform_user_id=u.id AND b.status='enabled' AND ip.status='enabled'
            AND ip.issuer=(SELECT trusted_issuer FROM platform_access.state WHERE singleton))
        AND EXISTS (SELECT 1 FROM platform_access.policy_revisions p
            JOIN platform_role.platform_role_assignments a ON a.role_id=p.platform_role_id
            JOIN platform_role.platform_roles r ON r.id=a.role_id
            WHERE a.platform_user_id=u.id AND a.status='active' AND a.revoked_at IS NULL
            AND r.status='active' AND p.domain='platform' AND p.valid_until_version IS NULL
            AND p.resource_type='installation_admin' AND p.action='access' AND p.effect='allow'
            AND p.data_scope='all' AND p.environment=(SELECT environment FROM platform_access.state WHERE singleton))
        AND NOT EXISTS (SELECT 1 FROM platform_access.policy_revisions p
            JOIN platform_role.platform_role_assignments a ON a.role_id=p.platform_role_id
            JOIN platform_role.platform_roles r ON r.id=a.role_id
            WHERE a.platform_user_id=u.id AND a.status='active' AND a.revoked_at IS NULL
            AND r.status='active' AND p.domain='platform' AND p.valid_until_version IS NULL
            AND p.effect='deny' AND p.environment=(SELECT environment FROM platform_access.state WHERE singleton)
            AND (p.resource_type='installation_admin' OR EXISTS (
                SELECT 1 FROM platform_access.admin_actions x WHERE x.resource_type=p.resource_type AND x.action=p.action)))
    ) THEN RAISE EXCEPTION 'last installation administrator must be retained' USING ERRCODE='P1002'; END IF;
    RETURN NULL;
END;
$$;
DO $$ DECLARE target text; BEGIN
    FOREACH target IN ARRAY ARRAY['platform_identity.platform_users','platform_identity.identity_providers',
        'platform_identity.identity_bindings','platform_role.platform_roles','platform_role.platform_role_assignments',
        'platform_access.policy_revisions','platform_access.installation_admin_activation'] LOOP
        EXECUTE format('CREATE CONSTRAINT TRIGGER keep_installation_admin AFTER INSERT OR UPDATE OR DELETE ON %s DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_access.preserve_installation_admin()',target);
    END LOOP;
END; $$;
