-- Guarded disposable schema reset only. Operational rollback retains diagnostic history.
DROP TABLE IF EXISTS platform_runtime.diagnostics RESTRICT;
