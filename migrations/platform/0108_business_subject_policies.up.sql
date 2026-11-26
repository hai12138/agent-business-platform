-- B3 T0: business permissions by subject (person / department / unit leader), additive to role policies.
CREATE TABLE platform_access.business_subject_policies (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL,
    business_version_id uuid NULL,
    subject jsonb NOT NULL,
    subject_kind text GENERATED ALWAYS AS (subject->>'kind') STORED,
    action text NOT NULL CHECK (btrim(action) <> ''),
    resource_type text NOT NULL CHECK (btrim(resource_type) <> ''),
    effect text NOT NULL CHECK (effect IN ('allow', 'deny')),
    data_scope text NOT NULL CHECK (data_scope IN (
        'all', 'organization', 'organization_unit', 'organization_subtree',
        'self_owned', 'explicit_resources', 'instance_participant')),
    field_scope text NULL CHECK (field_scope IN ('all_nodes', 'own_nodes')),
    resource_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
    environment text NOT NULL,
    valid_from_version bigint NOT NULL,
    valid_until_version bigint NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (jsonb_typeof(subject) = 'object' AND subject->>'kind' IN ('person', 'org_unit', 'unit_leader')),
    CHECK (jsonb_typeof(resource_ids) = 'array'),
    UNIQUE (business_id, subject, action, resource_type, environment, valid_from_version)
);

CREATE INDEX business_subject_policies_business_idx
    ON platform_access.business_subject_policies (business_id, environment)
    WHERE valid_until_version IS NULL;

CREATE FUNCTION platform_access.protect_subject_policy_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'subject policy history cannot be deleted' USING ERRCODE = '23514';
    END IF;
    IF (to_jsonb(NEW) - 'valid_until_version' - 'subject_kind') IS DISTINCT FROM
       (to_jsonb(OLD) - 'valid_until_version' - 'subject_kind') OR OLD.valid_until_version IS NOT NULL
       OR NEW.valid_until_version IS NULL THEN
        RAISE EXCEPTION 'subject policy is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER protect_subject_policy_history
    BEFORE UPDATE OR DELETE ON platform_access.business_subject_policies
    FOR EACH ROW EXECUTE FUNCTION platform_access.protect_subject_policy_history();

CREATE TABLE platform_business_policy.subject_dependencies (
    policy_id uuid NOT NULL,
    version bigint NOT NULL,
    subject jsonb NOT NULL,
    PRIMARY KEY (policy_id, version, subject),
    CHECK (jsonb_typeof(subject) = 'object')
);
CREATE TRIGGER subject_dependencies_append_only
    BEFORE UPDATE OR DELETE ON platform_business_policy.subject_dependencies
    FOR EACH ROW EXECUTE FUNCTION platform_access.protect_evidence();
