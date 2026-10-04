-- Local configuration references are metadata, never execution admission.
CREATE TABLE platform_content.configuration_snapshot (
    id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    configuration jsonb NOT NULL CHECK (jsonb_typeof(configuration)='object'),
    PRIMARY KEY (id,revision),
    UNIQUE (id,revision,digest),
    CHECK (configuration->>'id' IS NOT NULL AND (configuration->>'id')::uuid=id),
    CHECK (configuration->>'revision' IS NOT NULL AND (configuration->>'revision')::integer=revision)
);
CREATE TRIGGER immutable_configuration_snapshot BEFORE UPDATE OR DELETE
ON platform_content.configuration_snapshot
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE TABLE platform_content.configured_generation (
    id uuid PRIMARY KEY,
    asset_id uuid NOT NULL,
    source_revision integer NOT NULL,
    source_count integer NOT NULL CHECK (source_count BETWEEN 1 AND 20),
    source_digest text NOT NULL CHECK (source_digest ~ '^[0-9a-f]{64}$'),
    configuration_id uuid NOT NULL,
    configuration_revision integer NOT NULL,
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[0-9a-f]{64}$'),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL DEFAULT 'blocked' CHECK (state='blocked'),
    attempt integer NOT NULL DEFAULT 0 CHECK (attempt=0),
    UNIQUE (actor_id,asset_id,idempotency_key),
    FOREIGN KEY (configuration_id,configuration_revision,configuration_digest)
      REFERENCES platform_content.configuration_snapshot(id,revision,digest) ON DELETE RESTRICT,
    FOREIGN KEY (asset_id,source_revision,source_count)
      REFERENCES platform_content.asset_revision(asset_id,revision,source_count) ON DELETE RESTRICT
);
CREATE TRIGGER immutable_configured_generation BEFORE UPDATE OR DELETE
ON platform_content.configured_generation
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
