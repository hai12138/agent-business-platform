-- Stage E2a: storage consent per data source, per-dataset sync configuration and run records.
-- Business rows themselves live in platform_analytics (ext_* schemas); only counts, codes and
-- positions are recorded here, never values.
CREATE TABLE platform_dataset.source_storage_consent (
    source_id uuid PRIMARY KEY REFERENCES platform_integration.sources (id),
    tenant_id uuid NOT NULL REFERENCES platform_organization.organizations (id),
    allowed boolean NOT NULL,
    set_by uuid NOT NULL,
    set_at timestamptz NOT NULL DEFAULT now(),
    note text NOT NULL DEFAULT '' CHECK (char_length(note) <= 500)
);
CREATE TABLE platform_dataset.source_storage_consent_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id uuid NOT NULL REFERENCES platform_integration.sources (id),
    tenant_id uuid NOT NULL,
    allowed boolean NOT NULL,
    set_by uuid NOT NULL,
    set_at timestamptz NOT NULL DEFAULT now(),
    note text NOT NULL DEFAULT ''
);
CREATE TRIGGER consent_history_immutable
    BEFORE UPDATE OR DELETE ON platform_dataset.source_storage_consent_history
    FOR EACH ROW EXECUTE FUNCTION platform_dataset.immutable_row();

CREATE TABLE platform_dataset.sync_config (
    dataset_id uuid PRIMARY KEY REFERENCES platform_dataset.datasets (id),
    dataset_revision integer NOT NULL,
    mode text NOT NULL CHECK (mode IN ('full', 'incremental')),
    cursor_field text NULL,
    lookback_seconds integer NOT NULL DEFAULT 0 CHECK (lookback_seconds BETWEEN 0 AND 86400),
    interval_seconds integer NOT NULL CHECK (interval_seconds >= 60),
    retention_mode text NOT NULL DEFAULT 'forever' CHECK (retention_mode IN ('forever', 'days')),
    retention_days integer NULL CHECK (retention_days IS NULL OR retention_days BETWEEN 1 AND 36500),
    weekly_reconcile boolean NOT NULL DEFAULT false,
    state text NOT NULL DEFAULT 'active' CHECK (state IN ('active', 'paused', 'blocked')),
    state_reason text NULL,
    cursor_value jsonb NULL,
    next_run_at timestamptz NOT NULL DEFAULT now(),
    last_reconcile_at timestamptz NULL,
    last_retention_at timestamptz NULL,
    consecutive_failures integer NOT NULL DEFAULT 0,
    updated_by uuid NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dataset_id, dataset_revision)
        REFERENCES platform_dataset.dataset_revisions (dataset_id, revision),
    CHECK ((mode = 'incremental') = (cursor_field IS NOT NULL)),
    CHECK ((retention_mode = 'days') = (retention_days IS NOT NULL))
);

CREATE TABLE platform_dataset.sync_runs (
    id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES platform_dataset.datasets (id),
    source_id uuid NOT NULL REFERENCES platform_integration.sources (id),
    kind text NOT NULL CHECK (kind IN ('scheduled', 'manual', 'reconcile')),
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed', 'aborted')),
    requested_by uuid NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz NULL,
    finished_at timestamptz NULL,
    heartbeat_at timestamptz NULL,
    rows_read bigint NOT NULL DEFAULT 0,
    rows_written bigint NOT NULL DEFAULT 0,
    rows_rejected bigint NOT NULL DEFAULT 0,
    rejected_reasons jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(rejected_reasons) = 'object'),
    cursor_before jsonb NULL,
    cursor_after jsonb NULL,
    data_as_of timestamptz NULL,
    schema_check jsonb NULL,
    error_code text NULL
);
CREATE UNIQUE INDEX sync_run_open_dataset_idx ON platform_dataset.sync_runs (dataset_id)
    WHERE state IN ('queued', 'running');
CREATE UNIQUE INDEX sync_run_running_source_idx ON platform_dataset.sync_runs (source_id)
    WHERE state = 'running';
CREATE INDEX sync_runs_dataset_idx ON platform_dataset.sync_runs (dataset_id, created_at DESC);
