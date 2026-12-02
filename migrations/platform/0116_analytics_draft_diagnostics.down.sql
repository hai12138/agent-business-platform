-- Disposable fixture only: raw drafts are diagnostics and may be dropped.
ALTER TABLE platform_process_analytics.draft_request
    DROP COLUMN validation_errors,
    DROP COLUMN raw_output;
