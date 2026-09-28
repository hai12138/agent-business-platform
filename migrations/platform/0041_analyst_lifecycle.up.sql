-- Explicit owner cancellation and trusted model-failure outcomes never change S2 Business facts.
-- All existing 0035 source/retention guards remain unchanged for their original states.
ALTER TABLE platform_business.analyst_turns DROP CONSTRAINT IF EXISTS analyst_turns_status_check;
ALTER TABLE platform_business.analyst_turns ADD CONSTRAINT analyst_turns_status_check
    CHECK (status IN ('accepted','generating','questions','proposal','cancelled','failed'));
ALTER TABLE platform_business.analyst_outbox DROP CONSTRAINT IF EXISTS analyst_outbox_operation_check;
ALTER TABLE platform_business.analyst_outbox ADD CONSTRAINT analyst_outbox_operation_check
    CHECK (operation IN ('analyst.created','analyst.accepted','analyst.generating',
        'analyst.questions','analyst.proposal','analyst.confirmed','analyst.cancelled','analyst.failed',
        'analyst.archived'));
ALTER TABLE platform_business.analyst_outbox DROP CONSTRAINT IF EXISTS analyst_outbox_check;
ALTER TABLE platform_business.analyst_outbox ADD CONSTRAINT analyst_outbox_check
    CHECK ((turn_id IS NULL AND revision IS NULL AND confirmation_id IS NULL AND operation='analyst.created')
        OR (turn_id IS NOT NULL AND revision IS NOT NULL AND confirmation_id IS NULL
            AND operation IN ('analyst.accepted','analyst.generating','analyst.questions',
                'analyst.proposal','analyst.cancelled','analyst.failed'))
        OR (turn_id IS NULL AND revision IS NULL AND confirmation_id IS NOT NULL AND operation='analyst.confirmed')
        OR (turn_id IS NULL AND revision IS NOT NULL AND confirmation_id IS NULL AND operation='analyst.archived'));

CREATE OR REPLACE FUNCTION platform_business.analyst_cancel_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        RAISE EXCEPTION 'initial accepted Analyst turn required' USING ERRCODE='23514';
    END IF;
    IF OLD.status NOT IN ('accepted','generating') OR NEW.status<>'cancelled'
        OR NEW.revision<>OLD.revision+1
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'invalid Analyst cancellation transition' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_conversations c
        WHERE c.id=NEW.conversation_id AND c.owner_id=NEW.owner_id
        AND c.business_id=NEW.business_id AND c.status='active'
        AND c.revision=(NEW.payload->'request'->>'expected_conversation_revision')::integer) THEN
        RAISE EXCEPTION 'current Analyst cancellation source required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_business.analyst_failure_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        RAISE EXCEPTION 'initial accepted Analyst turn required' USING ERRCODE='23514';
    END IF;
    IF OLD.status<>'generating' OR NEW.status<>'failed' OR NEW.revision<>OLD.revision+1
        OR OLD.payload->'job' IS NULL OR OLD.payload->'job'='null'::jsonb
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'invalid Analyst failure transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
-- Transitions away from cancelled/failed still reach the old guard and are forbidden there.
CREATE OR REPLACE TRIGGER analyst_turn_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW WHEN (NEW.status NOT IN ('cancelled','failed'))
EXECUTE FUNCTION platform_business.analyst_turn_guard();
CREATE OR REPLACE TRIGGER analyst_cancel_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW WHEN (NEW.status = 'cancelled')
EXECUTE FUNCTION platform_business.analyst_cancel_guard();
CREATE OR REPLACE TRIGGER analyst_failure_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW WHEN (NEW.status = 'failed')
EXECUTE FUNCTION platform_business.analyst_failure_guard();

-- One immutable archive snapshot, not a new general Conversation revision subsystem.
-- The only supported Conversation transition remains creation revision 1 -> archive revision 2.
CREATE TABLE IF NOT EXISTS platform_business.analyst_archives (
    conversation_id uuid PRIMARY KEY
        REFERENCES platform_business.analyst_conversations(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision=2),
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=conversation_id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'revision')::integer=revision AND payload->>'status'='archived') IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_business.analyst_archive_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_conversations c
        WHERE c.id=NEW.conversation_id AND c.owner_id=NEW.owner_id AND c.revision=NEW.revision
        AND c.status='archived' AND c.payload=NEW.payload) THEN
        RAISE EXCEPTION 'Analyst archive source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER analyst_archive_source BEFORE INSERT ON platform_business.analyst_archives
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_archive_guard();
CREATE OR REPLACE TRIGGER analyst_archive_change BEFORE UPDATE OR DELETE ON platform_business.analyst_archives
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_archive_truncate BEFORE TRUNCATE ON platform_business.analyst_archives
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();

CREATE OR REPLACE FUNCTION platform_business.analyst_archive_outbox_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_archives a
        WHERE a.conversation_id=NEW.conversation_id AND a.owner_id=NEW.owner_id
        AND a.revision=NEW.revision AND (a.payload->>'trace_id')::uuid=NEW.trace_id) THEN
        RAISE EXCEPTION 'Analyst archive Outbox source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
-- Preserve the complete 0035 Outbox source guard for every existing operation.
CREATE OR REPLACE TRIGGER analyst_outbox_source BEFORE INSERT ON platform_business.analyst_outbox
FOR EACH ROW WHEN (NEW.operation <> 'analyst.archived')
EXECUTE FUNCTION platform_business.analyst_outbox_guard();
CREATE OR REPLACE TRIGGER analyst_archive_outbox_source BEFORE INSERT ON platform_business.analyst_outbox
FOR EACH ROW WHEN (NEW.operation = 'analyst.archived')
EXECUTE FUNCTION platform_business.analyst_archive_outbox_guard();
CREATE UNIQUE INDEX IF NOT EXISTS analyst_archived_event
ON platform_business.analyst_outbox(conversation_id) WHERE operation='analyst.archived';

CREATE OR REPLACE FUNCTION platform_business.analyst_archive_completion_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status='archived' AND NOT EXISTS (
        SELECT 1 FROM platform_business.analyst_archives a
        JOIN platform_business.analyst_outbox e ON e.conversation_id=a.conversation_id
        WHERE a.conversation_id=NEW.id AND a.owner_id=NEW.owner_id AND a.revision=NEW.revision
        AND a.payload=NEW.payload AND e.operation='analyst.archived'
        AND e.revision=a.revision AND e.owner_id=a.owner_id
        AND e.trace_id=(a.payload->>'trace_id')::uuid
    ) THEN
        RAISE EXCEPTION 'Analyst archive snapshot and Outbox required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS analyst_archive_complete ON platform_business.analyst_conversations;
CREATE CONSTRAINT TRIGGER analyst_archive_complete
AFTER INSERT OR UPDATE ON platform_business.analyst_conversations
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_business.analyst_archive_completion_guard();
