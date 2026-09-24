-- Disposable fixture only. Operational rollback MUST pause all command dispatch and retain facts.
-- Never run a pre-enforcement worker against guarded commands, or replay an unknown effect.
DROP TABLE IF EXISTS platform_runtime.command_admissions;
DROP FUNCTION IF EXISTS platform_runtime.admission_insert_guard();
DROP FUNCTION IF EXISTS platform_runtime.admission_immutable();
