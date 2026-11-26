-- B4: a business permission policy version may be defined by subjects alone.
ALTER TABLE platform_business_policy.versions DROP CONSTRAINT versions_definition_check;
ALTER TABLE platform_business_policy.versions ADD CONSTRAINT versions_definition_check CHECK (
    jsonb_typeof(definition) = 'object'
    AND (
        (definition ? 'any_of_roles' AND jsonb_typeof(definition->'any_of_roles') = 'array'
            AND jsonb_array_length(definition->'any_of_roles') BETWEEN 1 AND 100)
        OR (NOT definition ? 'any_of_roles' AND jsonb_typeof(definition->'any_of_subjects') = 'array'
            AND jsonb_array_length(definition->'any_of_subjects') BETWEEN 1 AND 50)
    )
);

-- Subject rules are per business version: the uniqueness key must include it.
ALTER TABLE platform_access.business_subject_policies
    DROP CONSTRAINT business_subject_policies_business_id_subject_action_resour_key;
CREATE UNIQUE INDEX business_subject_policies_rule_key ON platform_access.business_subject_policies (
    business_id, COALESCE(business_version_id, '00000000-0000-0000-0000-000000000000'::uuid),
    subject, action, resource_type, environment, valid_from_version);
