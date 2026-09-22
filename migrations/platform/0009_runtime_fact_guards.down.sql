-- Operational rollback retains these guards. Disposable schema reset only.
DROP TRIGGER IF EXISTS instance_guard ON platform_runtime.instances;
DROP TRIGGER IF EXISTS immutable_instance_truncate ON platform_runtime.instances;
DROP FUNCTION IF EXISTS platform_runtime.guard_instance();
