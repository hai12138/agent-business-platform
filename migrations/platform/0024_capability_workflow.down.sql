-- Disposable fixtures only. Operational rollback retains occurrences, results and unknown resumes.
DROP TABLE IF EXISTS platform_capability_workflow.occurrences RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_workflow.guard_change() RESTRICT;
DROP FUNCTION IF EXISTS platform_capability_workflow.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_capability_workflow RESTRICT;
