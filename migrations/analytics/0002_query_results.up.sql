-- C2a-2: short-lived analytics query results, shared by the API and the agent worker processes.
CREATE TABLE analytics.query_result (
    result_id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    business_id uuid NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX query_result_created_idx ON analytics.query_result (created_at);
