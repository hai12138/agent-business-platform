-- Disposable fixtures only; retain observation evidence in production.
DROP TABLE IF EXISTS platform_event_journal.entries RESTRICT;
DROP FUNCTION IF EXISTS platform_event_journal.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_event_journal RESTRICT;
