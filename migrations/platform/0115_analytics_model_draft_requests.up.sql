-- Stage C2b: AI draft requests and queued evaluation runs are executed by a worker outside any
-- request. Draft requests are durable rows (one open request per business); an evaluation run
-- remembers the restricted principal the tester chose.
CREATE TABLE platform_process_analytics.draft_request (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    requested_by uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed')),
    proposal jsonb NULL CHECK (proposal IS NULL OR jsonb_typeof(proposal) = 'object'),
    error_code text NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz NULL,
    finished_at timestamptz NULL,
    CHECK ((state = 'completed') = (proposal IS NOT NULL))
);
CREATE UNIQUE INDEX draft_request_open_idx
    ON platform_process_analytics.draft_request (business_id)
    WHERE state IN ('queued', 'running');
CREATE INDEX draft_request_business_idx
    ON platform_process_analytics.draft_request (business_id, created_at);

ALTER TABLE platform_process_analytics.evaluation_run ADD COLUMN restricted_user_id uuid NULL;
