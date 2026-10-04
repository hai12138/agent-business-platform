-- Platform governance only. No parser, normalized content, chunks or search index.
CREATE TABLE platform_content.generation (
    id uuid PRIMARY KEY,
    asset_id uuid NOT NULL,
    revision integer NOT NULL,
    source_count integer NOT NULL CHECK(source_count BETWEEN 1 AND 20),
    input_digest text NOT NULL CHECK (input_digest ~ '^[0-9a-f]{64}$'),
    adapter_profile text NOT NULL CHECK (adapter_profile='ragflow0272.pending_admission.v1'),
    engine_source_commit text NOT NULL CHECK (engine_source_commit ~ '^[0-9a-f]{40}$'),
    engine_image_digest text NOT NULL CHECK (engine_image_digest ~ '^sha256:[0-9a-f]{64}$'),
    processing_configuration text NOT NULL CHECK (processing_configuration='unconfigured'),
    model_configuration text NOT NULL CHECK (model_configuration='unconfigured'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    UNIQUE(id,asset_id,revision),
    FOREIGN KEY(asset_id,revision,source_count)
      REFERENCES platform_content.asset_revision(asset_id,revision,source_count)
      ON DELETE RESTRICT
);
CREATE TABLE platform_content.intent (
    id uuid PRIMARY KEY,
    generation_id uuid NOT NULL UNIQUE,
    asset_id uuid NOT NULL,
    revision integer NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    -- No admitted processing transport exists yet. Persist blocked capture only.
    state text NOT NULL CHECK(state='blocked'),
    state_revision integer NOT NULL CHECK(state_revision=1),
    attempt integer NOT NULL CHECK(attempt=0),
    blockers jsonb NOT NULL CHECK(blockers='["engine_not_admitted","model_not_admitted","processing_configuration_missing"]'::jsonb),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    FOREIGN KEY(generation_id,asset_id,revision)
      REFERENCES platform_content.generation(id,asset_id,revision) ON DELETE RESTRICT
);
CREATE TRIGGER immutable_generation BEFORE UPDATE OR DELETE ON platform_content.generation
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE TRIGGER immutable_intent BEFORE UPDATE OR DELETE ON platform_content.intent
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE INDEX intent_asset ON platform_content.intent(asset_id,created_at,id);
