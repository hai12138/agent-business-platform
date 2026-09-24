-- Disposable fixture only. Operational rollback disables admission and preserves history.
DROP TABLE IF EXISTS platform_publication.outbox;
DROP TABLE IF EXISTS platform_publication.lifecycle;
DROP TABLE IF EXISTS platform_publication.publications;
DROP TABLE IF EXISTS platform_publication.tests;
DROP TABLE IF EXISTS platform_publication.query_executions;
DROP TABLE IF EXISTS platform_publication.candidates;
DROP FUNCTION IF EXISTS platform_publication.reject_change();
DROP FUNCTION IF EXISTS platform_publication.lifecycle_guard();
DROP FUNCTION IF EXISTS platform_publication.candidate_source_guard();
DROP SCHEMA IF EXISTS platform_publication;
