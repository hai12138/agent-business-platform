-- B6: every tenant-owned resource root records its tenant (a root organization).
-- Existing rows belong to the single retained tenant; the column is immutable afterwards.
CREATE OR REPLACE FUNCTION platform_organization.tenant_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
        RAISE EXCEPTION 'tenant_id is immutable' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DO $$
DECLARE
    tenant uuid;
    target text;
BEGIN
    SELECT id INTO tenant FROM platform_organization.organizations WHERE status = 'enabled';
    IF tenant IS NULL OR (SELECT count(*) FROM platform_organization.organizations
                          WHERE status = 'enabled') <> 1 THEN
        RAISE EXCEPTION 'exactly one enabled root organization is required for backfill';
    END IF;
    FOREACH target IN ARRAY ARRAY[
        'platform_business.businesses', 'platform_agent.agents', 'platform_content.asset',
        'platform_integration.sources', 'platform_capability.catalog', 'platform_plugins.manifest',
        'platform_channel.channel', 'platform_egress.policies', 'platform_identity.service_identities'
    ] LOOP
        EXECUTE format('ALTER TABLE %s ADD COLUMN tenant_id uuid '
                       'REFERENCES platform_organization.organizations(id)', target);
        EXECUTE format('ALTER TABLE %s DISABLE TRIGGER USER', target);
        EXECUTE format('UPDATE %s SET tenant_id = %L', target, tenant);
        EXECUTE format('ALTER TABLE %s ENABLE TRIGGER USER', target);
        EXECUTE format('ALTER TABLE %s ALTER COLUMN tenant_id SET DEFAULT %L', target, tenant);
        EXECUTE format('ALTER TABLE %s ALTER COLUMN tenant_id SET NOT NULL', target);
        EXECUTE format('CREATE INDEX ON %s (tenant_id)', target);
        EXECUTE format('CREATE TRIGGER tenant_immutable BEFORE UPDATE OF tenant_id ON %s '
                       'FOR EACH ROW EXECUTE FUNCTION platform_organization.tenant_immutable()', target);
    END LOOP;
END $$;
