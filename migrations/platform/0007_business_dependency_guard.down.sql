-- Isolated test rollback only. Production rollback retains immutable evidence and guards.
DROP TRIGGER IF EXISTS immutable_dependency_truncate ON platform_business.dependency_edges;
