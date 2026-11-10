-- CR-PLATFORM-SIMPLIFY-001 3b-3a: page-approved model usage approvals.
-- model_approval holds the current approval per registry; model_approval_revision
-- is the immutable per-aggregate history; model_approval_outbox records the
-- approval lifecycle events (the shared provider outbox is admission-scoped).
CREATE TABLE IF NOT EXISTS platform_provider_execution.model_approval (
    registry_id uuid PRIMARY KEY
        REFERENCES platform_model_governance.registry(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision > 0),
    registry_revision bigint NOT NULL CHECK (registry_revision > 0),
    protocol text NOT NULL CHECK (protocol IN
        ('deepseek-chat/1','dashscope-compatible/1','openai-compatible/1')),
    endpoint text NOT NULL CHECK (length(endpoint) BETWEEN 1 AND 2048),
    allowed_addresses text[] NOT NULL
        CHECK (cardinality(allowed_addresses) BETWEEN 1 AND 16),
    currency text NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    input_minor_units_per_million bigint NOT NULL
        CHECK (input_minor_units_per_million BETWEEN 1 AND 1000000000),
    output_minor_units_per_million bigint
        CHECK (output_minor_units_per_million BETWEEN 1 AND 1000000000),
    price_reference jsonb NOT NULL,
    valid_until timestamptz NOT NULL,
    purposes text[] NOT NULL CHECK (
        purposes <@ ARRAY['connection_test','business_analysis','agent']::text[]
        AND 'connection_test' = ANY(purposes)),
    destination_id uuid NOT NULL,
    approved_by uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    approved_at timestamptz NOT NULL,
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 500),
    revoked boolean NOT NULL DEFAULT false,
    trace_id uuid NOT NULL,
    CHECK (valid_until <= approved_at + interval '365 days')
);
CREATE TABLE IF NOT EXISTS platform_provider_execution.model_approval_revision (
    registry_id uuid NOT NULL
        REFERENCES platform_model_governance.registry(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision > 0),
    registry_revision bigint NOT NULL CHECK (registry_revision > 0),
    protocol text NOT NULL,
    endpoint text NOT NULL,
    allowed_addresses text[] NOT NULL,
    currency text NOT NULL,
    input_minor_units_per_million bigint NOT NULL,
    output_minor_units_per_million bigint,
    price_reference jsonb NOT NULL,
    valid_until timestamptz NOT NULL,
    purposes text[] NOT NULL,
    destination_id uuid NOT NULL,
    approved_by uuid NOT NULL,
    approved_at timestamptz NOT NULL,
    reason text NOT NULL,
    revoked boolean NOT NULL,
    actor_id uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (registry_id,revision)
);
CREATE TABLE IF NOT EXISTS platform_provider_execution.model_approval_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    aggregate_id uuid NOT NULL,
    revision bigint NOT NULL,
    operation text NOT NULL CHECK (operation IN ('approval.set','approval.revoked')),
    actor_id uuid NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL
);
CREATE OR REPLACE FUNCTION platform_provider_execution.model_approval_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE latest bigint;
BEGIN
    SELECT revision INTO latest FROM platform_provider_execution.model_approval_revision
        WHERE registry_id=NEW.registry_id ORDER BY revision DESC LIMIT 1;
    IF latest IS NULL OR NEW.revision<>latest THEN
        RAISE EXCEPTION 'model approval revision source required' USING ERRCODE='23514';
    END IF;
    IF TG_OP='UPDATE' AND NEW.revision<>OLD.revision+1 THEN
        RAISE EXCEPTION 'model approval revision must advance by one' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS model_approval_guard ON platform_provider_execution.model_approval;
CREATE TRIGGER model_approval_guard BEFORE INSERT OR UPDATE
    ON platform_provider_execution.model_approval FOR EACH ROW
    EXECUTE FUNCTION platform_provider_execution.model_approval_guard();
CREATE OR REPLACE FUNCTION platform_provider_execution.model_approval_event_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE source record;
BEGIN
    SELECT * INTO source FROM platform_provider_execution.model_approval_revision
        WHERE registry_id=NEW.aggregate_id AND revision=NEW.revision;
    IF source.registry_id IS NULL OR source.actor_id<>NEW.actor_id
        OR source.trace_id<>NEW.trace_id OR source.created_at<>NEW.occurred_at THEN
        RAISE EXCEPTION 'event revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS model_approval_outbox_event ON platform_provider_execution.model_approval_outbox;
CREATE TRIGGER model_approval_outbox_event BEFORE INSERT
    ON platform_provider_execution.model_approval_outbox FOR EACH ROW
    EXECUTE FUNCTION platform_provider_execution.model_approval_event_guard();
CREATE OR REPLACE TRIGGER model_approval_revision_immutable BEFORE UPDATE OR DELETE
    ON platform_provider_execution.model_approval_revision FOR EACH ROW
    EXECUTE FUNCTION platform_provider_execution.immutable();
DROP TRIGGER IF EXISTS model_approval_outbox_immutable ON platform_provider_execution.model_approval_outbox;
CREATE TRIGGER model_approval_outbox_immutable BEFORE UPDATE OR DELETE
    ON platform_provider_execution.model_approval_outbox FOR EACH ROW
    EXECUTE FUNCTION platform_provider_execution.immutable();
DROP TRIGGER IF EXISTS model_approval_outbox_no_truncate ON platform_provider_execution.model_approval_outbox;
CREATE TRIGGER model_approval_outbox_no_truncate BEFORE TRUNCATE
    ON platform_provider_execution.model_approval_outbox FOR EACH STATEMENT
    EXECUTE FUNCTION platform_provider_execution.immutable();
