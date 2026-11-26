DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_access.business_subject_policies)
       OR EXISTS (SELECT 1 FROM platform_business_policy.subject_dependencies) THEN
        RAISE EXCEPTION 'retain business subject policies' USING ERRCODE = 'P1006';
    END IF;
END $$;
DROP TABLE platform_business_policy.subject_dependencies;
DROP TABLE platform_access.business_subject_policies;
DROP FUNCTION platform_access.protect_subject_policy_history();
