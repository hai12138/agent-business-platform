CREATE SCHEMA IF NOT EXISTS platform_event_journal;
CREATE TABLE IF NOT EXISTS platform_event_journal.entries (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    stream text NOT NULL,
    event_id uuid NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    PRIMARY KEY(stream,event_id)
);
CREATE OR REPLACE FUNCTION platform_event_journal.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'journal observation is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE TRIGGER journal_guard BEFORE UPDATE OR DELETE ON platform_event_journal.entries
FOR EACH ROW EXECUTE FUNCTION platform_event_journal.reject_change();
CREATE OR REPLACE TRIGGER journal_truncate BEFORE TRUNCATE ON platform_event_journal.entries
FOR EACH STATEMENT EXECUTE FUNCTION platform_event_journal.reject_change();
