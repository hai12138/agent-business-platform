CREATE SCHEMA IF NOT EXISTS platform_egress;
CREATE TABLE IF NOT EXISTS platform_egress.policies (
    id uuid PRIMARY KEY,
    revision integer NOT NULL CHECK (revision > 0),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    CHECK (payload ?& ARRAY['id','revision','scope','environment']),
    CHECK ((payload->>'id')::uuid = id AND (payload->>'revision')::integer = revision)
);
CREATE TABLE IF NOT EXISTS platform_egress.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    policy_id uuid NOT NULL REFERENCES platform_egress.policies(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE OR REPLACE FUNCTION platform_egress.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'egress history is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_egress.guard_policy() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR NEW.id <> OLD.id OR NEW.revision <> OLD.revision + 1
       OR NEW.payload->'scope' IS DISTINCT FROM OLD.payload->'scope'
       OR NEW.payload->'environment' IS DISTINCT FROM OLD.payload->'environment'
       OR NEW.payload->'business_id' IS DISTINCT FROM OLD.payload->'business_id'
       OR NEW.payload->'deployment_id' IS DISTINCT FROM OLD.payload->'deployment_id' THEN
        RAISE EXCEPTION 'egress policy boundary is immutable' USING ERRCODE='P1004';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER policy_guard BEFORE UPDATE OR DELETE ON platform_egress.policies
FOR EACH ROW EXECUTE FUNCTION platform_egress.guard_policy();
CREATE OR REPLACE TRIGGER policy_truncate BEFORE TRUNCATE ON platform_egress.policies
FOR EACH STATEMENT EXECUTE FUNCTION platform_egress.reject_change();
CREATE OR REPLACE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON platform_egress.outbox
FOR EACH ROW EXECUTE FUNCTION platform_egress.reject_change();
CREATE OR REPLACE TRIGGER outbox_truncate BEFORE TRUNCATE ON platform_egress.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_egress.reject_change();
