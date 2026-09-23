-- Future facts only: never backfill historical identity/organization writes.
CREATE SCHEMA IF NOT EXISTS platform_fact;
CREATE TABLE IF NOT EXISTS platform_fact.outbox (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    schema_version integer NOT NULL DEFAULT 1 CHECK (schema_version = 1),
    aggregate_id uuid NOT NULL,
    aggregate_type text NOT NULL,
    operation text NOT NULL CHECK (operation IN ('insert','update','delete')),
    actor_id uuid,
    actor_kind text NOT NULL CHECK (actor_kind IN ('human','service','unattributed')),
    trace_id uuid NOT NULL,
    transaction_id text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    facts jsonb NOT NULL,
    CHECK ((actor_id IS NULL) = (actor_kind = 'unattributed'))
);
CREATE OR REPLACE FUNCTION platform_fact.capture() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE row_fact jsonb; safe_fact jsonb; actor uuid; actor_type text; trace uuid;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW IS NOT DISTINCT FROM OLD THEN RETURN NEW; END IF;
    IF TG_OP = 'DELETE' THEN row_fact := to_jsonb(OLD); ELSE row_fact := to_jsonb(NEW); END IF;
    SELECT jsonb_object_agg(key, value) INTO safe_fact FROM jsonb_each(row_fact)
    WHERE key IN ('id','status','platform_user_id','identity_provider_id','organization_id',
        'organization_unit_id','parent_id','is_primary');
    actor := nullif(current_setting('abp.event_actor_id', true), '')::uuid;
    actor_type := CASE WHEN actor IS NULL THEN 'unattributed'
        ELSE nullif(current_setting('abp.event_actor_kind', true), '') END;
    trace := COALESCE(nullif(current_setting('abp.event_trace_id', true), '')::uuid, gen_random_uuid());
    INSERT INTO platform_fact.outbox
        (aggregate_id,aggregate_type,operation,actor_id,actor_kind,trace_id,transaction_id,facts)
    VALUES ((row_fact->>'id')::uuid,TG_ARGV[0],lower(TG_OP),actor,actor_type,trace,
        txid_current()::text,safe_fact);
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_fact.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'platform fact event is immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE TRIGGER fact_outbox_guard BEFORE UPDATE OR DELETE ON platform_fact.outbox
FOR EACH ROW EXECUTE FUNCTION platform_fact.reject_change();
CREATE OR REPLACE TRIGGER fact_outbox_truncate BEFORE TRUNCATE ON platform_fact.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_fact.reject_change();
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_identity.platform_users
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('platform_user');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_identity.identity_providers
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('identity_provider');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_identity.identity_bindings
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('identity_binding');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_identity.service_identities
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('service_identity');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_organization.organizations
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('organization');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_organization.organization_units
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('organization_unit');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_organization.organization_memberships
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('organization_membership');
CREATE OR REPLACE TRIGGER s4_fact_outbox AFTER INSERT OR UPDATE OR DELETE ON platform_organization.external_organization_bindings
FOR EACH ROW EXECUTE FUNCTION platform_fact.capture('external_organization_binding');
