CREATE SCHEMA platform_channel;
CREATE TABLE platform_channel.channel (
    id uuid PRIMARY KEY,
    revision integer NOT NULL CHECK (revision BETWEEN 1 AND 1000000000),
    environment text NOT NULL CHECK (environment='TEST'),
    mode text NOT NULL CHECK (mode='local_intent_only'),
    disabled boolean NOT NULL DEFAULT false,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);
CREATE TABLE platform_channel.channel_revision (
    channel_id uuid NOT NULL REFERENCES platform_channel.channel(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision BETWEEN 1 AND 1000000000),
    configuration jsonb NOT NULL CHECK (jsonb_typeof(configuration)='object'),
    canonical text NOT NULL,
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 2000),
    created_at timestamptz NOT NULL,
    PRIMARY KEY(channel_id,revision),
    CHECK ((configuration=jsonb_build_object('name',configuration->>'name',
        'environment','TEST','mode','local_intent_only')) IS TRUE),
    CHECK ((jsonb_typeof(configuration->'name')='string' AND
        length(btrim(configuration->>'name')) BETWEEN 1 AND 160 AND
        configuration->>'name'=btrim(configuration->>'name')) IS TRUE),
    CHECK ((canonical::jsonb=configuration) IS TRUE),
    CHECK (configuration_digest=encode(sha256(convert_to(canonical,'UTF8')),'hex'))
);
ALTER TABLE platform_channel.channel ADD CONSTRAINT channel_current_revision
FOREIGN KEY(id,revision) REFERENCES platform_channel.channel_revision(channel_id,revision)
DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE platform_channel.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    channel_id uuid NOT NULL,
    revision integer NOT NULL,
    operation text NOT NULL CHECK (operation IN ('create','update','publish','disable')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    FOREIGN KEY(channel_id,revision) REFERENCES platform_channel.channel_revision(channel_id,revision) ON DELETE RESTRICT,
    UNIQUE(channel_id,revision),
    CHECK ((payload=jsonb_build_object('schema','notification-channel.v1','id',id,
        'aggregate_id',channel_id,'revision',revision,'operation',operation,
        'actor_id',actor_id,'trace_id',trace_id)) IS TRUE)
);
CREATE TABLE platform_channel.channel_receipt (
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN ('create','update','publish','disable')),
    idempotency_key uuid NOT NULL,
    channel_id uuid NOT NULL,
    accepted_revision integer NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    event_id uuid NOT NULL REFERENCES platform_channel.outbox(id) ON DELETE RESTRICT,
    version integer,
    payload jsonb NOT NULL,
    PRIMARY KEY(actor_id,operation,idempotency_key),
    UNIQUE(channel_id,accepted_revision),
    FOREIGN KEY(channel_id,accepted_revision) REFERENCES platform_channel.channel_revision(channel_id,revision) ON DELETE RESTRICT,
    CHECK ((operation='publish')=(version IS NOT NULL)),
    CHECK (version IS NULL OR version=accepted_revision),
    CHECK ((payload=jsonb_build_object('channel_id',channel_id,'operation',operation,
        'idempotency_key',idempotency_key,'accepted_revision',accepted_revision,
        'event_id',event_id,'version',version)) IS TRUE)
);
CREATE TABLE platform_channel.channel_version (
    channel_id uuid NOT NULL,
    version integer NOT NULL,
    event_id uuid NOT NULL REFERENCES platform_channel.outbox(id) ON DELETE RESTRICT,
    published_at timestamptz NOT NULL,
    PRIMARY KEY(channel_id,version),
    FOREIGN KEY(channel_id,version) REFERENCES platform_channel.channel_revision(channel_id,revision) ON DELETE RESTRICT
);

CREATE FUNCTION platform_channel.immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'channel history immutable' USING ERRCODE='23514'; END $$;
CREATE FUNCTION platform_channel.channel_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 OR NEW.disabled THEN
            RAISE EXCEPTION 'initial channel draft required' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.id<>OLD.id OR NEW.revision<>OLD.revision+1 OR OLD.disabled
        OR NEW.environment<>OLD.environment OR NEW.mode<>OLD.mode
        OR NEW.owner_id<>OLD.owner_id OR NEW.created_at<>OLD.created_at THEN
        RAISE EXCEPTION 'channel transition conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_channel.revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent record; BEGIN
    SELECT * INTO parent FROM platform_channel.channel WHERE id=NEW.channel_id;
    IF parent.id IS NULL OR parent.revision<>NEW.revision OR parent.updated_at<>NEW.created_at
        OR parent.environment IS DISTINCT FROM NEW.configuration->>'environment'
        OR parent.mode IS DISTINCT FROM NEW.configuration->>'mode' THEN
        RAISE EXCEPTION 'channel revision source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_channel.event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r record; m record; BEGIN
    SELECT * INTO r FROM platform_channel.channel_revision
        WHERE channel_id=NEW.channel_id AND revision=NEW.revision;
    SELECT * INTO m FROM platform_channel.channel WHERE id=NEW.channel_id;
    IF r.channel_id IS NULL OR r.actor_id<>NEW.actor_id OR r.trace_id<>NEW.trace_id
        OR r.created_at<>NEW.occurred_at OR m.revision<>NEW.revision
        OR (NEW.revision=1 AND (NEW.operation<>'create' OR NEW.actor_id<>m.owner_id))
        OR (NEW.revision>1 AND NEW.operation='create')
        OR ((NEW.operation='disable')<>m.disabled) THEN
        RAISE EXCEPTION 'channel event source conflict' USING ERRCODE='23514';
    END IF;
    IF NEW.operation IN ('publish','disable') AND NOT EXISTS (
        SELECT 1 FROM platform_channel.channel_revision previous
        WHERE previous.channel_id=NEW.channel_id AND previous.revision=NEW.revision-1
        AND previous.configuration=r.configuration
        AND previous.configuration_digest=r.configuration_digest) THEN
        RAISE EXCEPTION 'channel publication/disable changed configuration' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_channel.receipt_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE e record; BEGIN
    SELECT * INTO e FROM platform_channel.outbox WHERE id=NEW.event_id;
    IF e.id IS NULL OR e.channel_id<>NEW.channel_id OR e.revision<>NEW.accepted_revision
        OR e.actor_id<>NEW.actor_id OR e.operation<>NEW.operation THEN
        RAISE EXCEPTION 'channel receipt source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_channel.version_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_channel.outbox e
        WHERE e.id=NEW.event_id AND e.channel_id=NEW.channel_id AND e.revision=NEW.version
        AND e.operation='publish' AND e.occurred_at=NEW.published_at) THEN
        RAISE EXCEPTION 'channel version source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_channel.atomic_command_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE e record; BEGIN
    SELECT * INTO e FROM platform_channel.outbox WHERE channel_id=NEW.id AND revision=NEW.revision;
    IF e.id IS NULL OR NOT EXISTS (SELECT 1 FROM platform_channel.channel_receipt r
        WHERE r.event_id=e.id AND r.channel_id=NEW.id AND r.accepted_revision=NEW.revision)
        OR ((e.operation='publish')<>(EXISTS (SELECT 1 FROM platform_channel.channel_version v
            WHERE v.event_id=e.id AND v.channel_id=NEW.id AND v.version=NEW.revision))) THEN
        RAISE EXCEPTION 'channel atomic event/receipt/version required' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER channel_state BEFORE INSERT OR UPDATE ON platform_channel.channel
FOR EACH ROW EXECUTE FUNCTION platform_channel.channel_guard();
CREATE TRIGGER channel_no_delete BEFORE DELETE ON platform_channel.channel
FOR EACH ROW EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER revision_source BEFORE INSERT ON platform_channel.channel_revision
FOR EACH ROW EXECUTE FUNCTION platform_channel.revision_guard();
CREATE TRIGGER revision_immutable BEFORE UPDATE OR DELETE ON platform_channel.channel_revision
FOR EACH ROW EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER event_source BEFORE INSERT ON platform_channel.outbox
FOR EACH ROW EXECUTE FUNCTION platform_channel.event_guard();
CREATE TRIGGER event_immutable BEFORE UPDATE OR DELETE ON platform_channel.outbox
FOR EACH ROW EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER receipt_source BEFORE INSERT ON platform_channel.channel_receipt
FOR EACH ROW EXECUTE FUNCTION platform_channel.receipt_guard();
CREATE TRIGGER receipt_immutable BEFORE UPDATE OR DELETE ON platform_channel.channel_receipt
FOR EACH ROW EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER version_source BEFORE INSERT ON platform_channel.channel_version
FOR EACH ROW EXECUTE FUNCTION platform_channel.version_guard();
CREATE TRIGGER version_immutable BEFORE UPDATE OR DELETE ON platform_channel.channel_version
FOR EACH ROW EXECUTE FUNCTION platform_channel.immutable();
CREATE CONSTRAINT TRIGGER channel_atomic_command AFTER INSERT OR UPDATE ON platform_channel.channel
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_channel.atomic_command_guard();
CREATE TRIGGER channel_no_truncate BEFORE TRUNCATE ON platform_channel.channel
FOR EACH STATEMENT EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER revision_no_truncate BEFORE TRUNCATE ON platform_channel.channel_revision
FOR EACH STATEMENT EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER event_no_truncate BEFORE TRUNCATE ON platform_channel.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER receipt_no_truncate BEFORE TRUNCATE ON platform_channel.channel_receipt
FOR EACH STATEMENT EXECUTE FUNCTION platform_channel.immutable();
CREATE TRIGGER version_no_truncate BEFORE TRUNCATE ON platform_channel.channel_version
FOR EACH STATEMENT EXECUTE FUNCTION platform_channel.immutable();
