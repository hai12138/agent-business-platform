CREATE SCHEMA platform_content;

CREATE FUNCTION platform_content.immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'immutable content evidence'; END $$;

CREATE TABLE platform_content.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_outbox BEFORE UPDATE OR DELETE ON platform_content.outbox
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.file (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 160),
    media_type text NOT NULL CHECK (media_type IN ('text/plain','text/markdown')),
    content bytea NOT NULL,
    byte_length integer NOT NULL CHECK (byte_length BETWEEN 1 AND 2097152),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    disabled boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    trace_id uuid NOT NULL,
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    CHECK (octet_length(content) = byte_length),
    CHECK (encode(sha256(content),'hex') = sha256),
    UNIQUE (id,sha256)
);
CREATE FUNCTION platform_content.file_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'retained file'; END IF;
    IF (to_jsonb(NEW) - 'disabled' - 'event_id') IS DISTINCT FROM
       (to_jsonb(OLD) - 'disabled' - 'event_id') OR OLD.disabled OR NOT NEW.disabled
       OR NEW.event_id = OLD.event_id THEN RAISE EXCEPTION 'immutable file'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER immutable_file BEFORE UPDATE OR DELETE ON platform_content.file
FOR EACH ROW EXECUTE FUNCTION platform_content.file_guard();

CREATE TABLE platform_content.capacity (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    original_bytes bigint NOT NULL CHECK (original_bytes BETWEEN 0 AND 67108864)
);
INSERT INTO platform_content.capacity VALUES (true,0);
CREATE FUNCTION platform_content.account_file() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE platform_content.capacity SET original_bytes=original_bytes+NEW.byte_length
    WHERE singleton;
    RETURN NEW;
END $$;
CREATE TRIGGER account_file AFTER INSERT ON platform_content.file
FOR EACH ROW EXECUTE FUNCTION platform_content.account_file();

CREATE TABLE platform_content.command_receipt (
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    idempotency_key uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN (
      'file.create','file.disable','knowledge_asset.create','knowledge_asset.update',
      'knowledge_asset.ingest','knowledge_asset.disable')),
    scope_id uuid NOT NULL,
    resource_id uuid NOT NULL,
    target_id uuid NOT NULL,
    accepted_revision integer CHECK(accepted_revision > 0),
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (actor_id,operation,scope_id,idempotency_key)
);
CREATE TRIGGER immutable_receipt BEFORE UPDATE OR DELETE ON platform_content.command_receipt
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
