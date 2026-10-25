-- CR-K01-BPP-001 sections 6/8: exact runtime observations, never execution grants.
CREATE TABLE platform_business_policy.runtime_audit (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    business_version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    capability_id uuid NOT NULL,
    policy_id uuid NOT NULL,
    requested_version text NOT NULL,
    definition_version integer,
    head_etag bigint,
    authority_version bigint NOT NULL CHECK (authority_version>=0),
    command_id uuid REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    phase text NOT NULL CHECK (phase IN ('capability','pending','dispatching','outcome_unknown','succeeded','failed')),
    decision text NOT NULL CHECK (decision IN ('allow','deny')),
    decision_code text NOT NULL,
    trace_id uuid NOT NULL,
    observed_at timestamptz NOT NULL CHECK (isfinite(observed_at)),
    transaction_rolled_back boolean NOT NULL,
    FOREIGN KEY (policy_id,business_id,definition_version)
        REFERENCES platform_business_policy.versions(policy_id,business_id,version) ON DELETE RESTRICT,
    FOREIGN KEY (policy_id,head_etag)
        REFERENCES platform_business_policy.command_receipts(policy_id,head_etag) ON DELETE RESTRICT,
    CHECK (definition_version IS NULL OR definition_version>0),
    CHECK (head_etag IS NULL OR head_etag>0),
    CHECK (definition_version IS NULL OR requested_version=definition_version::text),
    CHECK (decision<>'allow' OR (definition_version IS NOT NULL AND head_etag IS NOT NULL))
);
CREATE FUNCTION platform_business_policy.runtime_audit_source() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM platform_business.versions v
        CROSS JOIN LATERAL jsonb_array_elements(v.snapshot->'blueprint'->'capabilities') c
        WHERE v.id=NEW.business_version_id AND v.business_id=NEW.business_id
        AND c->>'id'=NEW.capability_id::text
        AND c->'authorization'->>'resource_id'=NEW.policy_id::text
        AND c->'authorization'->>'version'=NEW.requested_version) THEN
        RAISE EXCEPTION 'policy runtime audit source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.command_id IS NOT NULL AND NOT EXISTS (
        SELECT FROM platform_runtime.commands c WHERE c.id=NEW.command_id
        AND (c.actor_id,c.business_id,c.version_id)=(NEW.actor_id,NEW.business_id,NEW.business_version_id)) THEN
        RAISE EXCEPTION 'policy runtime command mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER runtime_audit_source BEFORE INSERT ON platform_business_policy.runtime_audit
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.runtime_audit_source();
CREATE TRIGGER runtime_audit_immutable BEFORE UPDATE OR DELETE ON platform_business_policy.runtime_audit
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.reject_history_change();
CREATE TRIGGER runtime_audit_no_truncate BEFORE TRUNCATE ON platform_business_policy.runtime_audit
    FOR EACH STATEMENT EXECUTE FUNCTION platform_business_policy.reject_history_change();
