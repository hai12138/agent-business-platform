CREATE OR REPLACE TRIGGER immutable_dependency_truncate
BEFORE TRUNCATE ON platform_business.dependency_edges
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
