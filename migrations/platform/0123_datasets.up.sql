-- Stage E1a: datasets (normalised descriptions of one external table/view or REST endpoint), their
-- immutable-once-confirmed revisions, structure snapshots and the durable structure-reading jobs a
-- worker executes outside any request. No business data rows are stored or read.
CREATE SCHEMA platform_dataset;

CREATE TABLE platform_dataset.datasets (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES platform_organization.organizations (id),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 120),
    description text NOT NULL DEFAULT '' CHECK (char_length(description) <= 2000),
    source_id uuid NOT NULL REFERENCES platform_integration.sources (id),
    binding_id uuid NOT NULL,
    binding_revision integer NOT NULL CHECK (binding_revision >= 1),
    kind text NOT NULL CHECK (kind IN ('postgresql_relation', 'rest_endpoint')),
    locator jsonb NOT NULL CHECK (jsonb_typeof(locator) = 'object'),
    current_revision integer NOT NULL DEFAULT 0 CHECK (current_revision >= 0),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz NULL,
    FOREIGN KEY (binding_id, binding_revision) REFERENCES platform_integration.bindings (id, revision)
);
CREATE INDEX datasets_tenant_idx ON platform_dataset.datasets (tenant_id);
CREATE INDEX datasets_source_idx ON platform_dataset.datasets (source_id);
CREATE TRIGGER tenant_immutable BEFORE UPDATE OF tenant_id ON platform_dataset.datasets
    FOR EACH ROW EXECUTE FUNCTION platform_organization.tenant_immutable();

CREATE TABLE platform_dataset.dataset_revisions (
    dataset_id uuid NOT NULL REFERENCES platform_dataset.datasets (id),
    revision integer NOT NULL CHECK (revision >= 1),
    state text NOT NULL CHECK (state IN ('draft', 'confirmed')),
    definition jsonb NOT NULL CHECK (jsonb_typeof(definition) = 'object'),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    confirmed_at timestamptz NULL,
    PRIMARY KEY (dataset_id, revision),
    CHECK ((state = 'confirmed') = (confirmed_at IS NOT NULL))
);
CREATE UNIQUE INDEX dataset_one_draft_idx ON platform_dataset.dataset_revisions (dataset_id)
    WHERE state = 'draft';

CREATE FUNCTION platform_dataset.guard_confirmed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.state = 'confirmed' THEN
        RAISE EXCEPTION 'confirmed dataset revisions are immutable' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER confirmed_immutable BEFORE UPDATE OR DELETE ON platform_dataset.dataset_revisions
    FOR EACH ROW EXECUTE FUNCTION platform_dataset.guard_confirmed();

CREATE TABLE platform_dataset.structure_snapshots (
    id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES platform_dataset.datasets (id),
    read_at timestamptz NOT NULL DEFAULT now(),
    source text NOT NULL CHECK (source IN ('catalog', 'openapi', 'sample')),
    content jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object')
);
CREATE INDEX structure_snapshots_dataset_idx
    ON platform_dataset.structure_snapshots (dataset_id, read_at DESC);

CREATE TABLE platform_dataset.dataset_jobs (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES platform_organization.organizations (id),
    dataset_id uuid NULL REFERENCES platform_dataset.datasets (id),
    source_id uuid NOT NULL REFERENCES platform_integration.sources (id),
    binding_id uuid NOT NULL,
    binding_revision integer NOT NULL CHECK (binding_revision >= 1),
    kind text NOT NULL CHECK (kind IN ('list_relations', 'read_structure', 'analyze')),
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed')),
    request jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(request) = 'object'),
    result jsonb NULL CHECK (result IS NULL OR jsonb_typeof(result) = 'object'),
    error_code text NULL,
    requested_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz NULL,
    finished_at timestamptz NULL,
    CHECK ((state = 'completed') = (result IS NOT NULL)),
    CHECK ((kind = 'list_relations') = (dataset_id IS NULL))
);
CREATE UNIQUE INDEX dataset_job_open_dataset_idx ON platform_dataset.dataset_jobs (dataset_id, kind)
    WHERE state IN ('queued', 'running') AND dataset_id IS NOT NULL;
CREATE UNIQUE INDEX dataset_job_open_source_idx ON platform_dataset.dataset_jobs (source_id, kind)
    WHERE state IN ('queued', 'running') AND dataset_id IS NULL;
CREATE INDEX dataset_jobs_open_idx ON platform_dataset.dataset_jobs (created_at)
    WHERE state IN ('queued', 'running');
