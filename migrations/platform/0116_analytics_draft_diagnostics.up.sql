-- Stage C2b: a failed AI draft keeps the raw model reply and its validation errors for diagnosis.
-- The reply is generated from the data dictionary only; it carries no process values.
ALTER TABLE platform_process_analytics.draft_request
    ADD COLUMN raw_output jsonb NULL,
    ADD COLUMN validation_errors jsonb NULL;
