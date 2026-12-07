-- Stage E6: a 问数 query over process data records which businesses' process data it read and the
-- version set pinned by the model (identifiers only, never values).
ALTER TABLE platform_dataqa.query_ledger
    ADD COLUMN process_sources jsonb NULL
        CHECK (process_sources IS NULL OR jsonb_typeof(process_sources) = 'array');
