-- No backfill: birth stamps prove that an opt-in intent accompanies a NEW source.
ALTER TABLE platform_agent.invocations ADD COLUMN IF NOT EXISTS delivery_created_xid xid8;
ALTER TABLE platform_agent.action_confirmations ADD COLUMN IF NOT EXISTS delivery_created_xid xid8;
CREATE SCHEMA IF NOT EXISTS platform_agent_delivery;
CREATE OR REPLACE FUNCTION platform_agent_delivery.stamp_source() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.delivery_created_xid:=pg_current_xact_id(); RETURN NEW; END; $$;
CREATE OR REPLACE TRIGGER delivery_birth BEFORE INSERT ON platform_agent.invocations
FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.stamp_source();
CREATE OR REPLACE TRIGGER delivery_birth BEFORE INSERT ON platform_agent.action_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.stamp_source();

CREATE TABLE IF NOT EXISTS platform_agent_delivery.intents (
    id uuid PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('query','action')),
    invocation_id uuid NOT NULL,
    query_id uuid GENERATED ALWAYS AS (CASE WHEN kind='query' THEN invocation_id END) STORED
        REFERENCES platform_agent.invocations(id) ON DELETE RESTRICT,
    action_id uuid GENERATED ALWAYS AS (CASE WHEN kind='action' THEN invocation_id END) STORED
        REFERENCES platform_agent.action_confirmations(id) ON DELETE RESTRICT,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    execution_id uuid NOT NULL UNIQUE,
    trace_id uuid NOT NULL,
    source_hash text NOT NULL CHECK (source_hash ~ '^[a-f0-9]{64}$'),
    gateway_payload_sha256 text NOT NULL CHECK (gateway_payload_sha256 IN (
        'fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05',
        'e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672')),
    created_at timestamptz NOT NULL,
    UNIQUE(kind,invocation_id)
);
CREATE TABLE IF NOT EXISTS platform_agent_delivery.attempts (
    id uuid PRIMARY KEY,
    intent_id uuid NOT NULL UNIQUE REFERENCES platform_agent_delivery.intents(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL,
    created_xid xid8 NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_agent_delivery.observations (
    id uuid PRIMARY KEY,
    attempt_id uuid NOT NULL REFERENCES platform_agent_delivery.attempts(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('outcome_unknown','platform_receipted','denied')),
    receipt_id uuid,
    created_at timestamptz NOT NULL,
    UNIQUE(attempt_id,status),
    CHECK ((status='platform_receipted')=(receipt_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS platform_agent_delivery.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    intent_id uuid NOT NULL REFERENCES platform_agent_delivery.intents(id) ON DELETE RESTRICT,
    object_id uuid NOT NULL,
    event_kind text NOT NULL CHECK (event_kind IN (
        'registered','attempted','outcome_unknown','platform_receipted','denied')),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    UNIQUE(event_kind,object_id)
);
CREATE INDEX IF NOT EXISTS delivery_observation_attempt ON platform_agent_delivery.observations(attempt_id);

CREATE OR REPLACE FUNCTION platform_agent_delivery.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Agent delivery facts are immutable' USING ERRCODE='23514'; END; $$;
CREATE OR REPLACE FUNCTION platform_agent_delivery.intent_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE source record;
BEGIN
    IF NEW.kind='query' THEN
        SELECT conversation_id,owner_id,execution_id,trace_id,integrity_hash,created_at,delivery_created_xid
        INTO source FROM platform_agent.invocations WHERE id=NEW.invocation_id;
    ELSE
        SELECT conversation_id,owner_id,execution_id,(payload->>'trace_id')::uuid AS trace_id,
            integrity_hash,(payload->>'created_at')::timestamptz AS created_at,delivery_created_xid
        INTO source FROM platform_agent.action_confirmations WHERE id=NEW.invocation_id;
    END IF;
    IF (source.delivery_created_xid=pg_current_xact_id()
        AND source.conversation_id=NEW.conversation_id AND source.owner_id=NEW.owner_id
        AND source.execution_id=NEW.execution_id AND source.trace_id=NEW.trace_id
        AND source.integrity_hash=NEW.source_hash AND source.created_at=NEW.created_at) IS NOT TRUE
        OR NOT EXISTS (SELECT FROM platform_conversation.heads c WHERE c.id=NEW.conversation_id
            AND c.owner_id=NEW.owner_id AND c.mode='runtime' AND c.status='active') THEN
        RAISE EXCEPTION 'new ordinary Agent delivery source required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER intent_source BEFORE INSERT ON platform_agent_delivery.intents
FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.intent_source_guard();
CREATE OR REPLACE FUNCTION platform_agent_delivery.attempt_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.created_xid:=pg_current_xact_id();
    IF NOT EXISTS (SELECT FROM platform_agent_delivery.intents WHERE id=NEW.intent_id AND created_at<=NEW.created_at) THEN
        RAISE EXCEPTION 'Agent delivery attempt source required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER attempt_source BEFORE INSERT ON platform_agent_delivery.attempts
FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.attempt_guard();
CREATE OR REPLACE FUNCTION platform_agent_delivery.observation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE attempt platform_agent_delivery.attempts; intent platform_agent_delivery.intents;
BEGIN
    SELECT * INTO attempt FROM platform_agent_delivery.attempts WHERE id=NEW.attempt_id FOR UPDATE;
    SELECT * INTO intent FROM platform_agent_delivery.intents WHERE id=attempt.intent_id;
    IF attempt.id IS NULL OR NEW.created_at<attempt.created_at OR EXISTS (
        SELECT FROM platform_agent_delivery.observations WHERE attempt_id=attempt.id
        AND status IN ('denied','platform_receipted')) THEN
        RAISE EXCEPTION 'Agent delivery observation transition rejected' USING ERRCODE='23514';
    END IF;
    IF NEW.status='denied' AND (attempt.created_xid=pg_current_xact_id()) IS NOT TRUE THEN
        RAISE EXCEPTION 'only unsent current attempt can be denied' USING ERRCODE='23514';
    END IF;
    IF NEW.status='platform_receipted' THEN
        IF intent.kind='query' THEN
            IF NOT EXISTS (SELECT FROM platform_agent.query_receipts r
                WHERE r.invocation_id=intent.invocation_id AND r.result_ref=NEW.receipt_id
                AND r.execution_id=intent.execution_id AND r.trace_id=intent.trace_id) THEN
                RAISE EXCEPTION 'Agent Query receipt source required' USING ERRCODE='23514';
            END IF;
        ELSE
            IF NOT EXISTS (SELECT FROM platform_agent.action_executions r
                WHERE r.invocation_id=intent.invocation_id AND r.id=NEW.receipt_id
                AND r.owner_id=intent.owner_id AND r.payload->>'invocation_hash'=intent.source_hash
                AND (r.payload->>'trace_id')::uuid=intent.trace_id) THEN
                RAISE EXCEPTION 'Agent Action receipt source required' USING ERRCODE='23514';
            END IF;
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER observation_source BEFORE INSERT ON platform_agent_delivery.observations
FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.observation_guard();

CREATE OR REPLACE FUNCTION platform_agent_delivery.outbox_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE source platform_agent_delivery.intents;
BEGIN
    SELECT * INTO source FROM platform_agent_delivery.intents WHERE id=NEW.intent_id;
    IF (source.owner_id=NEW.actor_id AND source.trace_id=NEW.trace_id) IS NOT TRUE OR NOT (
        (NEW.event_kind='registered' AND NEW.object_id=source.id)
        OR (NEW.event_kind='attempted' AND EXISTS (SELECT FROM platform_agent_delivery.attempts a
            WHERE a.id=NEW.object_id AND a.intent_id=source.id))
        OR (NEW.event_kind IN ('outcome_unknown','platform_receipted','denied') AND EXISTS (
            SELECT FROM platform_agent_delivery.observations o JOIN platform_agent_delivery.attempts a
            ON a.id=o.attempt_id WHERE o.id=NEW.object_id AND o.status=NEW.event_kind AND a.intent_id=source.id))
    ) THEN RAISE EXCEPTION 'Agent delivery Outbox source required' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER outbox_source BEFORE INSERT ON platform_agent_delivery.outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.outbox_guard();
CREATE OR REPLACE FUNCTION platform_agent_delivery.atomic_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE operation text;
BEGIN
    IF TG_TABLE_NAME='intents' THEN operation:='registered';
    ELSIF TG_TABLE_NAME='attempts' THEN operation:='attempted';
    ELSE operation:=NEW.status;
    END IF;
    IF NOT EXISTS (SELECT FROM platform_agent_delivery.outbox WHERE object_id=NEW.id AND event_kind=operation) THEN
        RAISE EXCEPTION 'Agent delivery atomic Outbox required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DO $$ DECLARE item text; BEGIN
    FOREACH item IN ARRAY ARRAY['intents','attempts','observations','outbox'] LOOP
        EXECUTE format('CREATE OR REPLACE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_agent_delivery.%I FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.reject_change()',item);
        EXECUTE format('CREATE OR REPLACE TRIGGER immutable_truncate BEFORE TRUNCATE ON platform_agent_delivery.%I FOR EACH STATEMENT EXECUTE FUNCTION platform_agent_delivery.reject_change()',item);
        IF item<>'outbox' THEN
            EXECUTE format('DROP TRIGGER IF EXISTS atomic_outbox ON platform_agent_delivery.%I',item);
            EXECUTE format('CREATE CONSTRAINT TRIGGER atomic_outbox AFTER INSERT ON platform_agent_delivery.%I DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent_delivery.atomic_guard()',item);
        END IF;
    END LOOP;
END; $$;
