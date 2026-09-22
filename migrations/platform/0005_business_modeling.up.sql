-- Platform-owned Business definitions only. No workflow/capability execution or provider tables.
CREATE SCHEMA IF NOT EXISTS platform_business;
CREATE TABLE IF NOT EXISTS platform_business.businesses (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS platform_business.drafts (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL UNIQUE REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision > 0),
    blueprint jsonb NOT NULL CHECK (jsonb_typeof(blueprint) = 'object'),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS platform_business.revisions (
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    number integer NOT NULL CHECK (number > 0),
    blueprint jsonb NOT NULL CHECK (jsonb_typeof(blueprint) = 'object'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (business_id, number)
);
CREATE TABLE IF NOT EXISTS platform_business.audit (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    operation text NOT NULL,
    revision integer NOT NULL,
    before_revision integer,
    version_id uuid,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (business_id, revision) REFERENCES platform_business.revisions(business_id, number)
);
CREATE TABLE IF NOT EXISTS platform_business.outbox (
    id uuid PRIMARY KEY REFERENCES platform_business.audit(id) ON DELETE RESTRICT,
    event_type text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS platform_business.proposals (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL,
    base_revision integer NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed')),
    FOREIGN KEY (business_id, base_revision)
        REFERENCES platform_business.revisions(business_id, number) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS platform_business.versions (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL,
    revision integer NOT NULL,
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    hash text NOT NULL CHECK (hash ~ '^[0-9a-f]{64}$'),
    UNIQUE (business_id, revision),
    FOREIGN KEY (business_id, revision)
        REFERENCES platform_business.revisions(business_id, number) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS platform_business.release_evidence (
    version_id uuid PRIMARY KEY REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    state text NOT NULL CHECK (state = 'Frozen'),
    recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION platform_business.reject_immutable_change()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'immutable Business evidence cannot be changed' USING ERRCODE = 'P1005';
END;
$$;
CREATE TABLE IF NOT EXISTS platform_business.dependency_edges (
    business_id uuid NOT NULL,
    revision integer NOT NULL,
    resource_kind text NOT NULL,
    resource_id uuid NOT NULL,
    resource_version text NOT NULL,
    path text NOT NULL,
    PRIMARY KEY (business_id, revision, resource_kind, resource_id, resource_version, path),
    FOREIGN KEY (business_id, revision)
        REFERENCES platform_business.revisions(business_id, number) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS business_dependency_target
    ON platform_business.dependency_edges(resource_kind, resource_id, resource_version);
CREATE OR REPLACE TRIGGER immutable_dependency
BEFORE UPDATE OR DELETE ON platform_business.dependency_edges
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_version
BEFORE UPDATE OR DELETE ON platform_business.versions
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_revision
BEFORE UPDATE OR DELETE ON platform_business.revisions
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_audit
BEFORE UPDATE OR DELETE ON platform_business.audit
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_outbox
BEFORE UPDATE OR DELETE ON platform_business.outbox
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_release_evidence
BEFORE UPDATE OR DELETE ON platform_business.release_evidence
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_version_truncate
BEFORE TRUNCATE ON platform_business.versions
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_revision_truncate
BEFORE TRUNCATE ON platform_business.revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_audit_truncate
BEFORE TRUNCATE ON platform_business.audit
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_outbox_truncate
BEFORE TRUNCATE ON platform_business.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER immutable_release_truncate
BEFORE TRUNCATE ON platform_business.release_evidence
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
