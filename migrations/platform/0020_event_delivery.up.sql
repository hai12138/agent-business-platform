CREATE SCHEMA IF NOT EXISTS platform_delivery;
CREATE TABLE IF NOT EXISTS platform_delivery.subscriptions (
    id uuid PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    CHECK (payload ? 'id' AND (payload->>'id')::uuid=id)
);
CREATE TABLE IF NOT EXISTS platform_delivery.deliveries (
    id uuid PRIMARY KEY,
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    subscription_id uuid NOT NULL REFERENCES platform_delivery.subscriptions(id) ON DELETE RESTRICT,
    event_id uuid NOT NULL,
    revision integer NOT NULL DEFAULT 1 CHECK (revision>0),
    state text NOT NULL CHECK (state IN ('pending','skipped','delivered','retry','dead')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts>=0),
    cycle_attempts integer NOT NULL DEFAULT 0 CHECK (cycle_attempts>=0),
    next_attempt_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    UNIQUE(subscription_id,event_id),
    CHECK (payload ? 'id' AND (payload->>'id')::uuid=event_id)
);
CREATE TABLE IF NOT EXISTS platform_delivery.inbox (
    consumer text NOT NULL,
    version integer NOT NULL,
    stream text NOT NULL,
    event_id uuid NOT NULL,
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(consumer,version,stream,event_id)
);
CREATE TABLE IF NOT EXISTS platform_delivery.attempts (
    id uuid PRIMARY KEY,
    delivery_id uuid NOT NULL REFERENCES platform_delivery.deliveries(id) ON DELETE RESTRICT,
    revision integer NOT NULL,
    outcome text NOT NULL,
    actor_id uuid,
    trace_id uuid,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(delivery_id,revision)
);
CREATE OR REPLACE FUNCTION platform_delivery.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'delivery evidence is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_delivery.guard_delivery() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.id <> OLD.id OR NEW.sequence <> OLD.sequence
       OR NEW.subscription_id <> OLD.subscription_id OR NEW.event_id <> OLD.event_id
       OR NEW.payload IS DISTINCT FROM OLD.payload OR NEW.revision <> OLD.revision+1
       OR OLD.state IN ('skipped','delivered') THEN
        RAISE EXCEPTION 'delivery identity is immutable' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER delivery_guard BEFORE UPDATE OR DELETE ON platform_delivery.deliveries
FOR EACH ROW EXECUTE FUNCTION platform_delivery.guard_delivery();
CREATE OR REPLACE TRIGGER delivery_truncate BEFORE TRUNCATE ON platform_delivery.deliveries
FOR EACH STATEMENT EXECUTE FUNCTION platform_delivery.reject_change();
CREATE OR REPLACE TRIGGER inbox_guard BEFORE UPDATE OR DELETE ON platform_delivery.inbox
FOR EACH ROW EXECUTE FUNCTION platform_delivery.reject_change();
CREATE OR REPLACE TRIGGER inbox_truncate BEFORE TRUNCATE ON platform_delivery.inbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_delivery.reject_change();
CREATE OR REPLACE TRIGGER attempts_guard BEFORE UPDATE OR DELETE ON platform_delivery.attempts
FOR EACH ROW EXECUTE FUNCTION platform_delivery.reject_change();
CREATE OR REPLACE TRIGGER attempts_truncate BEFORE TRUNCATE ON platform_delivery.attempts
FOR EACH STATEMENT EXECUTE FUNCTION platform_delivery.reject_change();
CREATE OR REPLACE TRIGGER subscription_guard BEFORE UPDATE OR DELETE ON platform_delivery.subscriptions
FOR EACH ROW EXECUTE FUNCTION platform_delivery.reject_change();
CREATE OR REPLACE TRIGGER subscription_truncate BEFORE TRUNCATE ON platform_delivery.subscriptions
FOR EACH STATEMENT EXECUTE FUNCTION platform_delivery.reject_change();
