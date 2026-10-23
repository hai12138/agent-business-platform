-- Empty owned-test rollback only; retained definitions require a compatible reader.
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_business_policy.heads) THEN
        RAISE EXCEPTION 'retained policy history prevents rollback' USING ERRCODE='23514';
    END IF;
END; $$;
ALTER TABLE platform_business_policy.heads DROP CONSTRAINT current_definition;
DROP TABLE platform_business_policy.role_dependencies, platform_business_policy.versions,
    platform_business_policy.heads;
DROP FUNCTION platform_business_policy.head_guard(), platform_business_policy.append_definition(),
    platform_business_policy.dependency_guard(), platform_business_policy.head_advanced(),
    platform_business_policy.reject_history_change();
DROP SCHEMA platform_business_policy;
