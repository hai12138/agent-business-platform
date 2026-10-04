CREATE SCHEMA IF NOT EXISTS platform_model_governance;
CREATE TABLE IF NOT EXISTS platform_model_governance.registry (
    id uuid PRIMARY KEY,
    revision bigint NOT NULL CHECK (revision > 0),
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    disabled boolean NOT NULL DEFAULT false,
    created_by uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_model_governance.registry_revision (
    aggregate_id uuid NOT NULL REFERENCES platform_model_governance.registry(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision > 0),
    configuration jsonb NOT NULL CHECK (jsonb_typeof(configuration) = 'object'),
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 2000),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (aggregate_id,revision)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_constraint WHERE conrelid=
        'platform_model_governance.registry'::regclass AND conname='registry_current_revision') THEN
        ALTER TABLE platform_model_governance.registry ADD CONSTRAINT registry_current_revision
        FOREIGN KEY (id,revision) REFERENCES platform_model_governance.registry_revision
        (aggregate_id,revision) DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
-- Owned by 0048; 0049 adds producers, not another Outbox or delivery mechanism.
CREATE TABLE IF NOT EXISTS platform_model_governance.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    aggregate_type text NOT NULL CHECK (aggregate_type IN ('registry','policy')),
    aggregate_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    operation text NOT NULL CHECK (operation IN ('registry.created','registry.revised',
        'registry.disabled','policy.created','policy.revised')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (aggregate_type,aggregate_id,revision),
    CHECK ((payload=jsonb_build_object('schema','model-governance.v1','id',id,
        'aggregate_type',aggregate_type,'aggregate_id',aggregate_id,'revision',revision,
        'operation',operation,'actor_id',actor_id,'trace_id',trace_id)) IS TRUE),
    CHECK (split_part(operation,'.',1)=aggregate_type)
);
CREATE OR REPLACE FUNCTION platform_model_governance.immutable() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    RAISE EXCEPTION 'model governance history immutable' USING ERRCODE='23514';
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.draft_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 OR NEW.disabled THEN
            RAISE EXCEPTION 'initial draft required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.id<>OLD.id OR NEW.revision<>OLD.revision+1
        OR NEW.environment<>OLD.environment OR NEW.created_by<>OLD.created_by
        OR NEW.created_at<>OLD.created_at OR (OLD.disabled AND NOT NEW.disabled) THEN
        RAISE EXCEPTION 'invalid metadata transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.revision_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE parent record; BEGIN
    EXECUTE format('SELECT * FROM platform_model_governance.%I WHERE id=$1',
        replace(TG_TABLE_NAME,'_revision','')) INTO parent USING NEW.aggregate_id;
    IF parent.id IS NULL OR parent.revision<>NEW.revision
        OR parent.environment IS DISTINCT FROM NEW.configuration->>'environment'
        OR parent.updated_at<>NEW.created_at THEN
        RAISE EXCEPTION 'revision source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.atomic_event_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE item record; BEGIN
    SELECT * INTO item FROM platform_model_governance.outbox
        WHERE aggregate_type=TG_TABLE_NAME AND aggregate_id=NEW.id AND revision=NEW.revision;
    IF item.id IS NULL OR item.occurred_at<>NEW.updated_at
        OR (NEW.revision=1 AND (item.actor_id<>NEW.created_by
            OR item.operation<>TG_TABLE_NAME||'.created')) THEN
        RAISE EXCEPTION 'metadata event required' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END; $$;
CREATE OR REPLACE FUNCTION platform_model_governance.event_source_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ DECLARE source record; BEGIN
    EXECUTE format('SELECT * FROM platform_model_governance.%I WHERE aggregate_id=$1 '
        'AND revision=$2',NEW.aggregate_type||'_revision') INTO source
        USING NEW.aggregate_id,NEW.revision;
    IF source.aggregate_id IS NULL OR source.actor_id<>NEW.actor_id
        OR source.trace_id<>NEW.trace_id OR source.created_at<>NEW.occurred_at THEN
        RAISE EXCEPTION 'event revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER registry_draft BEFORE INSERT OR UPDATE
    ON platform_model_governance.registry FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.draft_guard();
CREATE OR REPLACE TRIGGER registry_no_delete BEFORE DELETE
    ON platform_model_governance.registry FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
CREATE OR REPLACE TRIGGER registry_revision_source BEFORE INSERT
    ON platform_model_governance.registry_revision FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.revision_guard();
CREATE OR REPLACE TRIGGER registry_revision_immutable BEFORE UPDATE OR DELETE
    ON platform_model_governance.registry_revision FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
DROP TRIGGER IF EXISTS registry_atomic_event ON platform_model_governance.registry;
CREATE CONSTRAINT TRIGGER registry_atomic_event AFTER INSERT OR UPDATE
    ON platform_model_governance.registry DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.atomic_event_guard();
CREATE OR REPLACE TRIGGER metadata_event_source BEFORE INSERT
    ON platform_model_governance.outbox FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.event_source_guard();
CREATE OR REPLACE TRIGGER metadata_event_immutable BEFORE UPDATE OR DELETE
    ON platform_model_governance.outbox FOR EACH ROW
    EXECUTE FUNCTION platform_model_governance.immutable();
