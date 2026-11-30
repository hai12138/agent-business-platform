DO $$
DECLARE target text;
BEGIN
    FOREACH target IN ARRAY ARRAY[
        'platform_business.businesses', 'platform_agent.agents', 'platform_content.asset',
        'platform_integration.sources', 'platform_capability.catalog', 'platform_plugins.manifest',
        'platform_channel.channel', 'platform_egress.policies', 'platform_identity.service_identities'
    ] LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS tenant_immutable ON %s', target);
        EXECUTE format('ALTER TABLE %s DROP COLUMN IF EXISTS tenant_id', target);
    END LOOP;
END $$;
DROP FUNCTION IF EXISTS platform_organization.tenant_immutable();
