-- Empty disposable test schema only; never an operational rollback.
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_business_policy.runtime_audit) THEN
        RAISE EXCEPTION 'retained policy runtime audit blocks down' USING ERRCODE='23514';
    END IF;
END; $$;
DROP TABLE platform_business_policy.runtime_audit;
DROP FUNCTION platform_business_policy.runtime_audit_source();
