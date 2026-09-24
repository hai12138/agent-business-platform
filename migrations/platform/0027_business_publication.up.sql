CREATE SCHEMA IF NOT EXISTS platform_publication;
CREATE TABLE IF NOT EXISTS platform_publication.candidates (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    business_version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    capability_id uuid NOT NULL,
    digest text NOT NULL UNIQUE CHECK (digest ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    created_by uuid GENERATED ALWAYS AS ((payload->>'created_by')::uuid) STORED NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    UNIQUE (id,digest),
    UNIQUE (id,business_version_id,capability_id),
    CHECK (((payload->>'id')::uuid=id AND payload->>'digest'=digest
        AND (payload->'mapping'->>'business_id')::uuid=business_id
        AND (payload->'mapping'->>'business_version_id')::uuid=business_version_id
        AND (payload->'mapping'->>'capability_id')::uuid=capability_id) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_publication.query_executions (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL REFERENCES platform_publication.candidates(id) ON DELETE RESTRICT,
    digest text NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (id,candidate_id,digest),
    FOREIGN KEY (candidate_id,digest) REFERENCES platform_publication.candidates(id,digest),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND payload->>'digest'=digest AND (payload->>'actor_id')::uuid=actor_id) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_publication.tests (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL REFERENCES platform_publication.candidates(id) ON DELETE RESTRICT,
    digest text NOT NULL,
    state text NOT NULL CHECK (state IN ('passed','failed')),
    execution_ref uuid NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (id,candidate_id,digest,state),
    FOREIGN KEY (execution_ref,candidate_id,digest)
        REFERENCES platform_publication.query_executions(id,candidate_id,digest) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND payload->>'digest'=digest AND payload->>'state'=state
        AND (payload->>'execution_ref')::uuid=execution_ref) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_publication.publications (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL UNIQUE REFERENCES platform_publication.candidates(id) ON DELETE RESTRICT,
    test_id uuid NOT NULL REFERENCES platform_publication.tests(id) ON DELETE RESTRICT,
    digest text NOT NULL,
    test_state text NOT NULL DEFAULT 'passed' CHECK (test_state='passed'),
    payload jsonb NOT NULL,
    published_by uuid GENERATED ALWAYS AS ((payload->>'published_by')::uuid) STORED NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    business_version_id uuid NOT NULL,
    capability_id uuid NOT NULL,
    UNIQUE (business_version_id,capability_id),
    FOREIGN KEY (candidate_id,business_version_id,capability_id)
        REFERENCES platform_publication.candidates(id,business_version_id,capability_id),
    FOREIGN KEY (test_id,candidate_id,digest,test_state)
        REFERENCES platform_publication.tests(id,candidate_id,digest,state) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND (payload->>'test_id')::uuid=test_id
        AND (payload->>'enabled')::boolean AND (payload->>'revision')::bigint=1) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_publication.lifecycle (
    publication_id uuid PRIMARY KEY REFERENCES platform_publication.publications(id) ON DELETE RESTRICT,
    enabled boolean NOT NULL DEFAULT true,
    revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0)
);
CREATE TABLE IF NOT EXISTS platform_publication.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    aggregate_id uuid NOT NULL REFERENCES platform_publication.candidates(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    actor_id uuid GENERATED ALWAYS AS ((payload->>'actor_id')::uuid) STORED NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'aggregate_id')::uuid=aggregate_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_publication.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'publication evidence immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE TRIGGER candidate_guard BEFORE UPDATE OR DELETE ON platform_publication.candidates
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER candidate_truncate BEFORE TRUNCATE ON platform_publication.candidates
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE FUNCTION platform_publication.candidate_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM platform_business.versions v
        WHERE v.id=NEW.business_version_id AND v.business_id=NEW.business_id
        AND v.hash=NEW.payload->>'business_hash'
        AND EXISTS (SELECT 1 FROM jsonb_array_elements(v.snapshot->'blueprint'->'capabilities') c
            WHERE c=NEW.payload->'declaration' AND (c->>'id')::uuid=NEW.capability_id)
    ) THEN
        RAISE EXCEPTION 'publication source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER candidate_source BEFORE INSERT ON platform_publication.candidates
FOR EACH ROW EXECUTE FUNCTION platform_publication.candidate_source_guard();
CREATE OR REPLACE TRIGGER test_guard BEFORE UPDATE OR DELETE ON platform_publication.tests
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER execution_guard BEFORE UPDATE OR DELETE ON platform_publication.query_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER execution_truncate BEFORE TRUNCATE ON platform_publication.query_executions
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER test_truncate BEFORE TRUNCATE ON platform_publication.tests
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER publication_guard BEFORE UPDATE OR DELETE ON platform_publication.publications
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER publication_truncate BEFORE TRUNCATE ON platform_publication.publications
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_publication.outbox
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_publication.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE FUNCTION platform_publication.lifecycle_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.publication_id <> OLD.publication_id OR NOT OLD.enabled OR NEW.enabled
        OR NEW.revision <> OLD.revision + 1 THEN
        RAISE EXCEPTION 'invalid publication lifecycle transition' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER lifecycle_update BEFORE UPDATE ON platform_publication.lifecycle
FOR EACH ROW EXECUTE FUNCTION platform_publication.lifecycle_guard();
CREATE OR REPLACE TRIGGER lifecycle_delete BEFORE DELETE ON platform_publication.lifecycle
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER lifecycle_truncate BEFORE TRUNCATE ON platform_publication.lifecycle
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
