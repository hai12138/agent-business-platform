-- Additive governance history only; captured 0052 intent/generation remains immutable.
CREATE TABLE platform_content.processing_journal (
    intent_id uuid NOT NULL REFERENCES platform_content.intent(id) ON DELETE RESTRICT,
    state_revision integer NOT NULL CHECK (state_revision > 0),
    action text NOT NULL CHECK (action IN
      ('register','queue','claim','expire','cancel','observe','reconcile')),
    state jsonb NOT NULL,
    observation jsonb,
    disposition text NOT NULL CHECK (disposition IN ('applied','stale')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    command_key uuid NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(intent_id,state_revision),
    UNIQUE(intent_id,actor_id,command_key),
    CHECK ((state->>'state_revision')::integer = state_revision),
    CHECK ((state->>'intent_id')::uuid = intent_id),
    CHECK (state->>'state' IN
      ('blocked','queued','dispatching','pending_verification','failed','complete','cancelled'))
);
CREATE TRIGGER immutable_processing_journal BEFORE UPDATE OR DELETE
ON platform_content.processing_journal
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
