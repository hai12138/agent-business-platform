DO $$
DECLARE
    tenant uuid;
    target text;
BEGIN
    SELECT id INTO tenant FROM platform_organization.organizations WHERE status = 'enabled';
    IF tenant IS NULL OR (SELECT count(*) FROM platform_organization.organizations
                          WHERE status = 'enabled') <> 1 THEN
        RAISE EXCEPTION 'exactly one enabled root organization is required to restore the default';
    END IF;
    FOREACH target IN ARRAY ARRAY[
        'platform_business.businesses', 'platform_agent.agents', 'platform_content.asset',
        'platform_integration.sources', 'platform_capability.catalog', 'platform_plugins.manifest',
        'platform_channel.channel', 'platform_egress.policies', 'platform_identity.service_identities'
    ] LOOP
        EXECUTE format('ALTER TABLE %s ALTER COLUMN tenant_id SET DEFAULT %L', target, tenant);
    END LOOP;
END $$;
