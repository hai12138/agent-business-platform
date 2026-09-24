CREATE TABLE IF NOT EXISTS platform_agent.runtime_configurations (
    id uuid PRIMARY KEY,
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL UNIQUE REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    revision bigint NOT NULL CHECK (revision>0),
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'agent_id')::uuid=agent_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash AND (payload->>'revision')::bigint=revision
        AND payload->>'digest'=digest AND payload->>'environment'='TEST'
        AND jsonb_typeof(payload->'policy')='object') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_configuration_revisions (
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_configurations(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    PRIMARY KEY (configuration_id,revision),
    CHECK (((payload->>'id')::uuid=configuration_id AND (payload->>'revision')::bigint=revision
        AND payload->>'digest'=digest AND (payload->>'actor_id')::uuid=actor_id) IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_agent.runtime_configurations'::regclass
        AND conname='runtime_current_revision_fk') THEN
        ALTER TABLE platform_agent.runtime_configurations ADD CONSTRAINT runtime_current_revision_fk
        FOREIGN KEY (id,revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_agent.runtime_entry_subjects (
    configuration_id uuid NOT NULL,
    revision bigint NOT NULL,
    selector text NOT NULL CHECK (selector IN ('access_user','access_role','audience_user')),
    position integer NOT NULL CHECK (position>=0),
    user_id uuid REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    role_id uuid REFERENCES platform_role.business_roles(id) ON DELETE RESTRICT,
    PRIMARY KEY (configuration_id,revision,selector,position),
    UNIQUE (configuration_id,revision,selector,user_id),
    UNIQUE (configuration_id,revision,selector,role_id),
    FOREIGN KEY (configuration_id,revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision),
    CHECK (((selector IN ('access_user','audience_user') AND user_id IS NOT NULL AND role_id IS NULL)
        OR (selector='access_role' AND role_id IS NOT NULL AND user_id IS NULL)) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.runtime_configuration_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL,
    revision bigint NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    FOREIGN KEY (configuration_id,revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'revision')::bigint=revision AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation'='runtime.configured') IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.runtime_configuration_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 THEN
            RAISE EXCEPTION 'initial runtime configuration revision required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.id<>OLD.id OR NEW.agent_id<>OLD.agent_id
        OR NEW.agent_version_id<>OLD.agent_version_id OR NEW.agent_hash<>OLD.agent_hash
        OR NEW.revision<>OLD.revision+1 THEN
        RAISE EXCEPTION 'invalid runtime configuration revision transition' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_agent.versions
        WHERE id=NEW.agent_version_id AND agent_id=NEW.agent_id AND hash=NEW.agent_hash
        AND jsonb_typeof(NEW.payload->'policy'->'channels')='array'
        AND jsonb_array_length(NEW.payload->'policy'->'channels')>0
        AND (NEW.payload->'policy'->'channels') <@ (payload->'configuration'->'channel_intent')) THEN
        RAISE EXCEPTION 'runtime configuration version mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_configurations
        WHERE id=NEW.configuration_id AND revision=NEW.revision AND digest=NEW.digest
        AND payload=NEW.payload) THEN
        RAISE EXCEPTION 'runtime configuration revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_subject_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE policy jsonb;
BEGIN
    SELECT payload->'policy' INTO policy FROM platform_agent.runtime_configuration_revisions
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision;
    IF NOT ((NEW.selector='access_user' AND policy->'access'->>'kind'='users'
        AND policy->'access'->'user_ids'->>NEW.position=NEW.user_id::text)
        OR (NEW.selector='access_role' AND policy->'access'->>'kind'='business_roles'
        AND policy->'access'->'role_ids'->>NEW.position=NEW.role_id::text)
        OR (NEW.selector='audience_user'
        AND policy->'test_audience_user_ids'->>NEW.position=NEW.user_id::text)) IS TRUE THEN
        RAISE EXCEPTION 'runtime configuration selector mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_subjects_complete() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE policy jsonb; access_users jsonb; access_roles jsonb; audience jsonb;
BEGIN
    policy := NEW.payload->'policy';
    SELECT COALESCE(jsonb_agg(user_id ORDER BY position) FILTER (WHERE selector='access_user'), '[]'::jsonb),
        COALESCE(jsonb_agg(role_id ORDER BY position) FILTER (WHERE selector='access_role'), '[]'::jsonb),
        COALESCE(jsonb_agg(user_id ORDER BY position) FILTER (WHERE selector='audience_user'), '[]'::jsonb)
        INTO access_users,access_roles,audience FROM platform_agent.runtime_entry_subjects
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision;
    IF NOT ((policy->'access'->>'kind'='users' AND access_users=policy->'access'->'user_ids'
            AND jsonb_array_length(access_users)>0 AND access_roles='[]'::jsonb)
        OR (policy->'access'->>'kind'='business_roles' AND access_roles=policy->'access'->'role_ids'
            AND jsonb_array_length(access_roles)>0 AND access_users='[]'::jsonb)) IS TRUE
        OR audience IS DISTINCT FROM policy->'test_audience_user_ids' OR jsonb_array_length(audience)=0 THEN
        RAISE EXCEPTION 'runtime configuration selectors incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.runtime_event_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_configuration_revisions
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision AND actor_id=NEW.actor_id
        AND payload->>'trace_id'=NEW.payload->>'trace_id') THEN
        RAISE EXCEPTION 'runtime configuration event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER runtime_configuration_source BEFORE INSERT OR UPDATE ON platform_agent.runtime_configurations
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_configuration_guard();
CREATE OR REPLACE TRIGGER runtime_configuration_delete BEFORE DELETE ON platform_agent.runtime_configurations
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_configuration_truncate BEFORE TRUNCATE ON platform_agent.runtime_configurations
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_revision_source BEFORE INSERT ON platform_agent.runtime_configuration_revisions
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_revision_guard();
CREATE OR REPLACE TRIGGER runtime_revision_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_configuration_revisions
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_revision_truncate BEFORE TRUNCATE ON platform_agent.runtime_configuration_revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
DROP TRIGGER IF EXISTS runtime_revision_complete ON platform_agent.runtime_configuration_revisions;
CREATE CONSTRAINT TRIGGER runtime_revision_complete AFTER INSERT ON platform_agent.runtime_configuration_revisions
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_subjects_complete();
CREATE OR REPLACE TRIGGER runtime_subject_source BEFORE INSERT ON platform_agent.runtime_entry_subjects
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_subject_guard();
CREATE OR REPLACE TRIGGER runtime_subject_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_entry_subjects
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_subject_truncate BEFORE TRUNCATE ON platform_agent.runtime_entry_subjects
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_event_source BEFORE INSERT ON platform_agent.runtime_configuration_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.runtime_event_source_guard();
CREATE OR REPLACE TRIGGER runtime_event_change BEFORE UPDATE OR DELETE ON platform_agent.runtime_configuration_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER runtime_event_truncate BEFORE TRUNCATE ON platform_agent.runtime_configuration_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
