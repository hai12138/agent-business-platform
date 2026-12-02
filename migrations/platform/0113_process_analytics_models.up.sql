-- Stage C2b: per-business process analytics model (draft, immutable versions, published pointer)
-- and its accuracy-test evidence. Tenancy is inherited from the business row.
CREATE SCHEMA IF NOT EXISTS platform_process_analytics;

CREATE TABLE platform_process_analytics.model_draft (
    business_id uuid PRIMARY KEY REFERENCES platform_business.businesses (id),
    revision integer NOT NULL CHECK (revision >= 1),
    content jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object'),
    updated_by uuid NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE platform_process_analytics.model_version (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    number integer NOT NULL CHECK (number >= 1),
    content jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object'),
    content_hash text NOT NULL CHECK (content_hash ~ '^[a-f0-9]{64}$'),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, number),
    UNIQUE (id, business_id)
);

CREATE TABLE platform_process_analytics.model_publication (
    business_id uuid PRIMARY KEY,
    version_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    published_by uuid NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (version_id, business_id)
        REFERENCES platform_process_analytics.model_version (id, business_id)
);

CREATE TABLE platform_process_analytics.evaluation_run (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL,
    version_id uuid NOT NULL,
    content_hash text NOT NULL CHECK (content_hash ~ '^[a-f0-9]{64}$'),
    model_registry_id uuid NULL,
    model_registry_version text NULL,
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed')),
    selection_accuracy numeric NULL CHECK (selection_accuracy BETWEEN 0 AND 1),
    numeric_ok boolean NULL,
    permission_ok boolean NULL,
    coverage_ok boolean NULL,
    passed boolean NULL,
    error_code text NULL,
    requested_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz NULL,
    FOREIGN KEY (version_id, business_id)
        REFERENCES platform_process_analytics.model_version (id, business_id),
    CHECK ((state = 'completed') = (passed IS NOT NULL))
);
CREATE INDEX evaluation_run_version_idx
    ON platform_process_analytics.evaluation_run (business_id, version_id, created_at);
-- At most one open run per model version.
CREATE UNIQUE INDEX evaluation_run_open_idx
    ON platform_process_analytics.evaluation_run (version_id)
    WHERE state IN ('queued', 'running');

CREATE TABLE platform_process_analytics.evaluation_case_result (
    run_id uuid NOT NULL REFERENCES platform_process_analytics.evaluation_run (id),
    example_id text NOT NULL,
    negative boolean NOT NULL,
    selection_ok boolean NOT NULL,
    numeric_ok boolean NULL,
    selection jsonb NULL,
    detail text NOT NULL DEFAULT '',
    PRIMARY KEY (run_id, example_id)
);

CREATE FUNCTION platform_process_analytics.immutable_row() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'process analytics model versions and case results are immutable'
        USING ERRCODE = '23514';
END $$;

CREATE TRIGGER model_version_immutable
    BEFORE UPDATE OR DELETE ON platform_process_analytics.model_version
    FOR EACH ROW EXECUTE FUNCTION platform_process_analytics.immutable_row();
CREATE TRIGGER evaluation_case_result_immutable
    BEFORE UPDATE OR DELETE ON platform_process_analytics.evaluation_case_result
    FOR EACH ROW EXECUTE FUNCTION platform_process_analytics.immutable_row();
