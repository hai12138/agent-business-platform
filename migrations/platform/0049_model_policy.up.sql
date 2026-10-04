-- Requires 0048 (including its shared Outbox/functions) and 0031 Agent storage.
CREATE TABLE IF NOT EXISTS platform_model_governance.policy (
    id uuid PRIMARY KEY,
    revision bigint NOT NULL CHECK (revision>0),
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    disabled boolean NOT NULL DEFAULT false CHECK (disabled=false),
    scope text NOT NULL CHECK (scope IN ('platform','agent')),
    pool text NOT NULL CHECK (pool IN ('platform_ai','agent_runtime')),
    agent_id uuid REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    created_by uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    UNIQUE NULLS NOT DISTINCT (scope,pool,environment,agent_id),
    CHECK ((scope='platform' AND agent_id IS NULL)
        OR (scope='agent' AND agent_id IS NOT NULL AND pool='agent_runtime'))
);
CREATE TABLE IF NOT EXISTS platform_model_governance.policy_revision (
    aggregate_id uuid NOT NULL REFERENCES platform_model_governance.policy(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    configuration jsonb NOT NULL CHECK (jsonb_typeof(configuration)='object'),
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 2000),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (aggregate_id,revision)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_constraint WHERE conrelid=
        'platform_model_governance.policy'::regclass AND conname='policy_current_revision') THEN
        ALTER TABLE platform_model_governance.policy ADD CONSTRAINT policy_current_revision
        FOREIGN KEY (id,revision) REFERENCES platform_model_governance.policy_revision
        (aggregate_id,revision) DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_model_governance.policy_model_reference (
    policy_id uuid NOT NULL,
    policy_revision bigint NOT NULL,
    binding_key text NOT NULL,
    model_id uuid NOT NULL,
    model_revision bigint NOT NULL,
    PRIMARY KEY (policy_id,policy_revision,binding_key),
    FOREIGN KEY (policy_id,policy_revision) REFERENCES platform_model_governance.policy_revision
        (aggregate_id,revision) ON DELETE RESTRICT,
    FOREIGN KEY (model_id,model_revision) REFERENCES platform_model_governance.registry_revision
        (aggregate_id,revision) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS platform_model_governance.policy_parent_reference (
    policy_id uuid NOT NULL,
    policy_revision bigint NOT NULL,
    parent_id uuid NOT NULL,
    parent_revision bigint NOT NULL,
    PRIMARY KEY (policy_id,policy_revision),
    FOREIGN KEY (policy_id,policy_revision) REFERENCES platform_model_governance.policy_revision
        (aggregate_id,revision) ON DELETE RESTRICT,
    FOREIGN KEY (parent_id,parent_revision) REFERENCES platform_model_governance.policy_revision
        (aggregate_id,revision) ON DELETE RESTRICT
);
CREATE OR REPLACE FUNCTION platform_model_governance.policy_scope_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    IF NEW.scope<>OLD.scope OR NEW.pool<>OLD.pool OR NEW.agent_id IS DISTINCT FROM OLD.agent_id THEN
        RAISE EXCEPTION 'policy ownership immutable' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.policy_revision_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE owner record; BEGIN
    SELECT * INTO owner FROM platform_model_governance.policy WHERE id=NEW.aggregate_id;
    IF (NEW.configuration->>'scope' IS DISTINCT FROM owner.scope)
        OR (NEW.configuration->>'pool' IS DISTINCT FROM owner.pool)
        OR ((NEW.configuration->>'agent_id')::uuid IS DISTINCT FROM owner.agent_id)
        OR jsonb_typeof(NEW.configuration->'bindings') IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'policy revision ownership mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.policy_edges_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE config jsonb; target record; parent record; BEGIN
    IF TG_TABLE_NAME='policy_model_reference' THEN
        SELECT configuration INTO config FROM platform_model_governance.policy_revision
            WHERE aggregate_id=NEW.policy_id AND revision=NEW.policy_revision;
        SELECT configuration INTO target FROM platform_model_governance.registry_revision
            WHERE aggregate_id=NEW.model_id AND revision=NEW.model_revision;
        IF (config->'bindings'->NEW.binding_key IS DISTINCT FROM jsonb_build_object(
            'resource_id',NEW.model_id,'version',NEW.model_revision::text))
            OR config->>'environment' IS DISTINCT FROM target.configuration->>'environment' THEN
            RAISE EXCEPTION 'model edge mismatch' USING ERRCODE='23514';
        END IF;
    ELSE
        SELECT * INTO target FROM platform_model_governance.policy WHERE id=NEW.policy_id;
        SELECT * INTO parent FROM platform_model_governance.policy WHERE id=NEW.parent_id;
        SELECT configuration INTO config FROM platform_model_governance.policy_revision
            WHERE aggregate_id=NEW.policy_id AND revision=NEW.policy_revision;
        IF parent.scope IS DISTINCT FROM 'platform' OR target.scope IS DISTINCT FROM 'agent'
            OR parent.pool IS DISTINCT FROM target.pool
            OR parent.environment IS DISTINCT FROM target.environment
            OR config->'parent_policy' IS DISTINCT FROM jsonb_build_object(
                'resource_id',NEW.parent_id,'version',NEW.parent_revision::text) THEN
            RAISE EXCEPTION 'parent edge mismatch' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.policy_edges_complete() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    IF (SELECT count(*) FROM platform_model_governance.policy_model_reference
        WHERE policy_id=NEW.aggregate_id AND policy_revision=NEW.revision)
        <> (SELECT count(*) FROM jsonb_object_keys(NEW.configuration->'bindings'))
        OR ((NEW.configuration->>'scope'='agent') IS DISTINCT FROM EXISTS (
            SELECT FROM platform_model_governance.policy_parent_reference
            WHERE policy_id=NEW.aggregate_id AND policy_revision=NEW.revision)) THEN
        RAISE EXCEPTION 'policy reference edges incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END; $$;
CREATE OR REPLACE TRIGGER policy_revision_owner BEFORE INSERT
    ON platform_model_governance.policy_revision FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.policy_revision_guard();
CREATE OR REPLACE TRIGGER policy_model_source BEFORE INSERT
    ON platform_model_governance.policy_model_reference FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.policy_edges_guard();
CREATE OR REPLACE TRIGGER policy_parent_source BEFORE INSERT
    ON platform_model_governance.policy_parent_reference FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.policy_edges_guard();
DROP TRIGGER IF EXISTS policy_edges_complete ON platform_model_governance.policy_revision;
CREATE CONSTRAINT TRIGGER policy_edges_complete AFTER INSERT
    ON platform_model_governance.policy_revision DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.policy_edges_complete();
CREATE OR REPLACE TRIGGER policy_scope BEFORE UPDATE ON platform_model_governance.policy
    FOR EACH ROW EXECUTE FUNCTION platform_model_governance.policy_scope_guard();
CREATE OR REPLACE TRIGGER policy_draft BEFORE INSERT OR UPDATE ON platform_model_governance.policy
    FOR EACH ROW EXECUTE FUNCTION platform_model_governance.draft_guard();
CREATE OR REPLACE TRIGGER policy_no_delete BEFORE DELETE ON platform_model_governance.policy
    FOR EACH ROW EXECUTE FUNCTION platform_model_governance.immutable();
CREATE OR REPLACE TRIGGER policy_revision_source BEFORE INSERT
    ON platform_model_governance.policy_revision FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.revision_guard();
CREATE OR REPLACE TRIGGER policy_revision_immutable BEFORE UPDATE OR DELETE
    ON platform_model_governance.policy_revision FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
CREATE OR REPLACE TRIGGER policy_model_immutable BEFORE UPDATE OR DELETE
    ON platform_model_governance.policy_model_reference FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
CREATE OR REPLACE TRIGGER policy_parent_immutable BEFORE UPDATE OR DELETE
    ON platform_model_governance.policy_parent_reference FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
DROP TRIGGER IF EXISTS policy_atomic_event ON platform_model_governance.policy;
CREATE CONSTRAINT TRIGGER policy_atomic_event AFTER INSERT OR UPDATE
    ON platform_model_governance.policy DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.atomic_event_guard();
