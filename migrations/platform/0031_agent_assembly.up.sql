CREATE SCHEMA IF NOT EXISTS platform_agent;
CREATE TABLE IF NOT EXISTS platform_agent.agents (
    id uuid PRIMARY KEY,
    revision bigint NOT NULL CHECK (revision>0),
    created_by uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'revision')::bigint=revision
        AND (payload->>'created_by')::uuid=created_by
        AND (payload->>'created_at')::timestamptz=created_at
        AND (payload->>'updated_at')::timestamptz=updated_at
        AND jsonb_typeof(payload->'configuration')='object') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.revisions (
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    PRIMARY KEY (agent_id,revision),
    CHECK (((payload->>'agent_id')::uuid=agent_id AND (payload->>'revision')::bigint=revision
        AND (payload->>'actor_id')::uuid=actor_id) IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='platform_agent.agents'::regclass
        AND conname='agent_current_revision_fk') THEN
        ALTER TABLE platform_agent.agents ADD CONSTRAINT agent_current_revision_fk
        FOREIGN KEY (id,revision) REFERENCES platform_agent.revisions(agent_id,revision)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_agent.versions (
    id uuid PRIMARY KEY,
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    revision bigint NOT NULL,
    hash text NOT NULL CHECK (hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (agent_id,revision),
    FOREIGN KEY (agent_id,revision) REFERENCES platform_agent.revisions(agent_id,revision),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'agent_id')::uuid=agent_id
        AND (payload->>'revision')::bigint=revision AND payload->>'integrity_hash'=hash
        AND (payload->>'actor_id')::uuid=actor_id
        AND jsonb_typeof(payload->'capabilities')='array') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.version_capabilities (
    version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    position integer NOT NULL CHECK (position>=0),
    publication_id uuid NOT NULL REFERENCES platform_publication.publications(id) ON DELETE RESTRICT,
    candidate_id uuid NOT NULL,
    digest text NOT NULL,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    business_version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    business_hash text NOT NULL CHECK (business_hash ~ '^[a-f0-9]{64}$'),
    capability_id uuid NOT NULL,
    capability_version text NOT NULL CHECK (length(capability_version) BETWEEN 1 AND 200),
    payload jsonb NOT NULL,
    PRIMARY KEY (version_id,publication_id),
    UNIQUE (version_id,position),
    FOREIGN KEY (candidate_id,digest) REFERENCES platform_publication.candidates(id,digest),
    FOREIGN KEY (candidate_id,business_version_id,capability_id)
        REFERENCES platform_publication.candidates(id,business_version_id,capability_id),
    CHECK (((payload->>'publication_id')::uuid=publication_id
        AND (payload->>'candidate_id')::uuid=candidate_id AND payload->>'digest'=digest
        AND (payload->>'business_id')::uuid=business_id
        AND (payload->>'business_version_id')::uuid=business_version_id
        AND payload->>'business_hash'=business_hash
        AND (payload->>'capability_id')::uuid=capability_id
        AND payload->>'capability_version'=capability_version) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    aggregate_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'aggregate_id')::uuid=aggregate_id
        AND (payload->>'actor_id')::uuid=actor_id) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'agent history immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_agent.draft_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 THEN
            RAISE EXCEPTION 'agent initial revision required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.id<>OLD.id OR NEW.revision<>OLD.revision+1
        OR NEW.created_by<>OLD.created_by OR NEW.created_at<>OLD.created_at THEN
        RAISE EXCEPTION 'invalid agent revision transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.revision_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.agents
        WHERE id=NEW.agent_id AND revision=NEW.revision
        AND payload->'configuration'=NEW.payload->'configuration'
        AND updated_at=(NEW.payload->>'created_at')::timestamptz
        AND (NEW.revision<>1 OR created_by=NEW.actor_id)) THEN
        RAISE EXCEPTION 'agent revision source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.version_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.revisions
        WHERE agent_id=NEW.agent_id AND revision=NEW.revision
        AND payload->'configuration'=NEW.payload->'configuration')
        OR COALESCE((SELECT jsonb_agg(c->'publication_id' ORDER BY ordinal)
            FROM jsonb_array_elements(NEW.payload->'capabilities') WITH ORDINALITY AS source(c,ordinal)),
            '[]'::jsonb) IS DISTINCT FROM NEW.payload->'configuration'->'publication_ids' THEN
        RAISE EXCEPTION 'agent version source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.capability_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_publication.publications p
        JOIN platform_publication.candidates c ON c.id=p.candidate_id
        JOIN platform_publication.lifecycle l ON l.publication_id=p.id
        JOIN platform_business.versions b ON b.id=c.business_version_id
        JOIN platform_agent.versions a ON a.id=NEW.version_id
        WHERE p.id=NEW.publication_id AND l.enabled AND c.id=NEW.candidate_id
        AND c.digest=NEW.digest AND p.digest=NEW.digest AND c.business_id=NEW.business_id
        AND b.business_id=NEW.business_id AND b.id=NEW.business_version_id
        AND b.hash=NEW.business_hash AND c.payload->>'business_hash'=NEW.business_hash
        AND c.capability_id=NEW.capability_id
        AND c.payload->'declaration'->>'version'=NEW.capability_version
        AND a.payload->'capabilities'->NEW.position=NEW.payload) THEN
        RAISE EXCEPTION 'agent capability source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.version_capabilities_complete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF COALESCE((SELECT jsonb_agg(payload ORDER BY position)
        FROM platform_agent.version_capabilities WHERE version_id=NEW.id), '[]'::jsonb)
        IS DISTINCT FROM NEW.payload->'capabilities' THEN
        RAISE EXCEPTION 'agent version capability references incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER agent_draft_source BEFORE INSERT OR UPDATE ON platform_agent.agents
FOR EACH ROW EXECUTE FUNCTION platform_agent.draft_guard();
CREATE OR REPLACE TRIGGER agent_draft_delete BEFORE DELETE ON platform_agent.agents
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_draft_truncate BEFORE TRUNCATE ON platform_agent.agents
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_revision_source BEFORE INSERT ON platform_agent.revisions
FOR EACH ROW EXECUTE FUNCTION platform_agent.revision_source_guard();
CREATE OR REPLACE TRIGGER agent_revision_change BEFORE UPDATE OR DELETE ON platform_agent.revisions
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_revision_truncate BEFORE TRUNCATE ON platform_agent.revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_version_source BEFORE INSERT ON platform_agent.versions
FOR EACH ROW EXECUTE FUNCTION platform_agent.version_source_guard();
CREATE OR REPLACE TRIGGER agent_version_change BEFORE UPDATE OR DELETE ON platform_agent.versions
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_version_truncate BEFORE TRUNCATE ON platform_agent.versions
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS agent_version_complete ON platform_agent.versions;
CREATE CONSTRAINT TRIGGER agent_version_complete AFTER INSERT ON platform_agent.versions
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_agent.version_capabilities_complete();
CREATE OR REPLACE TRIGGER agent_capability_source BEFORE INSERT ON platform_agent.version_capabilities
FOR EACH ROW EXECUTE FUNCTION platform_agent.capability_source_guard();
CREATE OR REPLACE TRIGGER agent_capability_change BEFORE UPDATE OR DELETE ON platform_agent.version_capabilities
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_capability_truncate BEFORE TRUNCATE ON platform_agent.version_capabilities
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_outbox_change BEFORE UPDATE OR DELETE ON platform_agent.outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER agent_outbox_truncate BEFORE TRUNCATE ON platform_agent.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
