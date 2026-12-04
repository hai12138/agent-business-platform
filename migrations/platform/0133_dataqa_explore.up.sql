-- Stage E5: explore queries are recorded in the 问数 query ledger with their kind (field names and
-- the aggregation only, never values; detail queries also record how many rows were returned), and
-- AI-assisted explore requests (a sentence translated to a structured selection by the model; the
-- worker never executes the selection) are queued like AI drafts.
ALTER TABLE platform_dataqa.query_ledger
    ADD COLUMN query_kind text NOT NULL DEFAULT 'query' CHECK (query_kind IN ('query', 'explore')),
    ADD COLUMN explore_kind text NULL CHECK (explore_kind IN ('aggregate', 'distribution', 'detail', 'pivot')),
    ADD COLUMN detail_rows integer NULL CHECK (detail_rows IS NULL OR detail_rows >= 0),
    ADD CONSTRAINT query_ledger_explore_pair_check CHECK ((query_kind = 'explore') = (explore_kind IS NOT NULL));

CREATE TABLE platform_dataqa.explore_request (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    draft boolean NOT NULL,
    version_id uuid NULL REFERENCES platform_business.versions (id),
    question text NOT NULL CHECK (char_length(question) BETWEEN 1 AND 500),
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed')),
    requested_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz NULL,
    finished_at timestamptz NULL,
    result jsonb NULL,
    raw_output jsonb NULL,
    validation_errors jsonb NULL,
    error_code text NULL,
    CHECK (draft = (version_id IS NULL))
);
CREATE UNIQUE INDEX explore_request_open_idx ON platform_dataqa.explore_request (business_id, requested_by)
    WHERE state IN ('queued', 'running');
CREATE INDEX explore_request_latest_idx ON platform_dataqa.explore_request (business_id, requested_by, created_at DESC);
