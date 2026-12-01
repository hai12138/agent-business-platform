-- C2a-1: process-data analytics store (database platform_analytics). Derived from the platform
-- runtime tables by the projection worker; every row carries tenant_id and business_id.
CREATE SCHEMA analytics;
CREATE SCHEMA analytics_views;
REVOKE ALL ON SCHEMA analytics, analytics_views FROM PUBLIC;

CREATE TABLE analytics.projection_state (
    stream text PRIMARY KEY CHECK (stream IN ('instances', 'tasks')),
    cursor_updated_at timestamptz NOT NULL DEFAULT '1970-01-01 00:00:00+00',
    cursor_id uuid NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000',
    data_as_of timestamptz NULL,
    last_run_at timestamptz NULL,
    last_success_at timestamptz NULL,
    last_error text NULL
);
INSERT INTO analytics.projection_state (stream) VALUES ('instances'), ('tasks');

CREATE TABLE analytics.process_instance (
    instance_id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    business_id uuid NOT NULL,
    version_id uuid NOT NULL,
    applicant_id uuid NOT NULL,
    applicant_unit_id uuid NULL,
    applicant_unit_name text NULL,
    status_id uuid NOT NULL,
    status_label text NULL,
    workflow_state text NOT NULL,
    current_node_id text NULL,
    current_node_name text NULL,
    source text NOT NULL,
    started_at timestamptz NOT NULL,
    completed_at timestamptz NULL,
    duration_seconds numeric NULL CHECK (duration_seconds IS NULL OR duration_seconds >= 0),
    fields jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(fields) = 'object'),
    source_updated_at timestamptz NOT NULL,
    projected_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX process_instance_tenant_business_started_idx
    ON analytics.process_instance (tenant_id, business_id, started_at);
CREATE INDEX process_instance_business_status_idx
    ON analytics.process_instance (business_id, workflow_state);
CREATE INDEX process_instance_applicant_idx ON analytics.process_instance (business_id, applicant_id);

CREATE TABLE analytics.node_fact (
    task_id uuid PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES analytics.process_instance (instance_id) ON DELETE CASCADE,
    tenant_id uuid NOT NULL,
    business_id uuid NOT NULL,
    version_id uuid NOT NULL,
    node_id text NOT NULL,
    node_name text NULL,
    state text NOT NULL,
    handler_id uuid NULL,
    outcome text NULL,
    started_at timestamptz NOT NULL,
    completed_at timestamptz NULL,
    duration_seconds numeric NULL CHECK (duration_seconds IS NULL OR duration_seconds >= 0),
    overdue boolean NULL,
    return_count integer NOT NULL DEFAULT 0 CHECK (return_count >= 0),
    transfer_count integer NOT NULL DEFAULT 0 CHECK (transfer_count >= 0),
    source_updated_at timestamptz NOT NULL,
    projected_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX node_fact_tenant_business_node_idx
    ON analytics.node_fact (tenant_id, business_id, node_id, started_at);
CREATE INDEX node_fact_instance_idx ON analytics.node_fact (instance_id);
CREATE INDEX node_fact_handler_idx ON analytics.node_fact (business_id, handler_id);

CREATE TABLE analytics.participant (
    instance_id uuid NOT NULL REFERENCES analytics.process_instance (instance_id) ON DELETE CASCADE,
    user_id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    business_id uuid NOT NULL,
    is_applicant boolean NOT NULL DEFAULT false,
    handled_nodes text[] NOT NULL DEFAULT '{}',
    PRIMARY KEY (instance_id, user_id)
);
CREATE INDEX participant_user_idx ON analytics.participant (tenant_id, business_id, user_id);

CREATE TABLE analytics.time_spine (day date PRIMARY KEY);
INSERT INTO analytics.time_spine (day)
SELECT d::date FROM generate_series('2020-01-01'::date, '2040-12-31'::date, interval '1 day') AS d;

CREATE TABLE analytics.view_catalog (
    view_name text PRIMARY KEY CHECK (view_name ~ '^[a-z][a-z0-9_]{0,62}$'),
    tenant_id uuid NOT NULL,
    business_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('process', 'node')),
    node_id text NULL,
    version_ids uuid[] NOT NULL,
    columns jsonb NOT NULL CHECK (jsonb_typeof(columns) = 'array'),
    generated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX view_catalog_business_idx ON analytics.view_catalog (tenant_id, business_id);
