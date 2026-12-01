-- B7b: new tenant-owned rows must name their tenant explicitly; the single-tenant default of 0110 goes.
DO $$
DECLARE target text;
BEGIN
    FOREACH target IN ARRAY ARRAY[
        'platform_business.businesses', 'platform_agent.agents', 'platform_content.asset',
        'platform_integration.sources', 'platform_capability.catalog', 'platform_plugins.manifest',
        'platform_channel.channel', 'platform_egress.policies', 'platform_identity.service_identities'
    ] LOOP
        EXECUTE format('ALTER TABLE %s ALTER COLUMN tenant_id DROP DEFAULT', target);
    END LOOP;
END $$;
