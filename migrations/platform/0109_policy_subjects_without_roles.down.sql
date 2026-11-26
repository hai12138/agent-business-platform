DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_business_policy.versions WHERE NOT definition ? 'any_of_roles') THEN
        RAISE EXCEPTION 'retain subject-only policy versions' USING ERRCODE = 'P1006';
    END IF;
END $$;
ALTER TABLE platform_business_policy.versions DROP CONSTRAINT versions_definition_check;
ALTER TABLE platform_business_policy.versions ADD CONSTRAINT versions_definition_check CHECK (
    jsonb_typeof(definition) = 'object' AND definition ? 'any_of_roles'
    AND jsonb_typeof(definition->'any_of_roles') = 'array'
    AND jsonb_array_length(definition->'any_of_roles') BETWEEN 1 AND 100
);

DROP INDEX platform_access.business_subject_policies_rule_key;
ALTER TABLE platform_access.business_subject_policies ADD CONSTRAINT business_subject_policies_business_id_subject_action_resour_key
    UNIQUE (business_id, subject, action, resource_type, environment, valid_from_version);
