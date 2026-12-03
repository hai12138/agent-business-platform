-- Stage E3a: ledger of 问数 queries — structure only (metric names, group-by names, filter fields),
-- never values, never SQL.
CREATE TABLE platform_dataqa.query_ledger (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    version_id uuid NULL REFERENCES platform_business.versions (id),
    preview boolean NOT NULL DEFAULT false,
    caller_id uuid NOT NULL,
    metrics text[] NOT NULL,
    group_by text[] NOT NULL DEFAULT '{}',
    filter_fields text[] NOT NULL DEFAULT '{}',
    row_count integer NOT NULL DEFAULT 0 CHECK (row_count >= 0),
    duration_ms integer NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
    data_as_of timestamptz NULL,
    row_rules_applied boolean NOT NULL DEFAULT false,
    error_code text NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX query_ledger_business_idx ON platform_dataqa.query_ledger (business_id, created_at DESC);
CREATE FUNCTION platform_dataqa.immutable_ledger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'query ledger rows are immutable' USING ERRCODE = '23514';
END $$;
CREATE TRIGGER query_ledger_guard BEFORE UPDATE OR DELETE ON platform_dataqa.query_ledger
    FOR EACH ROW EXECUTE FUNCTION platform_dataqa.immutable_ledger();
