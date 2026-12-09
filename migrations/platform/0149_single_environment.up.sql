-- CR-SINGLE-ENVIRONMENT S2: the platform has one environment. The stored value stays TEST; the nine
-- checks that still allowed PROD now allow TEST only. Refuses to run while any row holds another value.
DO $$
DECLARE target text; found bigint;
BEGIN
    FOREACH target IN ARRAY ARRAY['platform_integration.bindings', 'platform_model_governance.registry', 'platform_model_governance.policy', 'platform_content.file', 'platform_content.command_receipt', 'platform_content.asset', 'platform_release.candidate', 'platform_release.deployment', 'platform_release.channel'] LOOP
        EXECUTE format('SELECT count(*) FROM %s WHERE environment <> ''TEST''', target) INTO found;
        IF found > 0 THEN
            RAISE EXCEPTION 'environment other than TEST exists in %', target;
        END IF;
    END LOOP;
END $$;
ALTER TABLE platform_integration.bindings DROP CONSTRAINT bindings_environment_check;
ALTER TABLE platform_integration.bindings ADD CONSTRAINT bindings_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_model_governance.registry DROP CONSTRAINT registry_environment_check;
ALTER TABLE platform_model_governance.registry ADD CONSTRAINT registry_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_model_governance.policy DROP CONSTRAINT policy_environment_check;
ALTER TABLE platform_model_governance.policy ADD CONSTRAINT policy_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_content.file DROP CONSTRAINT file_environment_check;
ALTER TABLE platform_content.file ADD CONSTRAINT file_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_content.command_receipt DROP CONSTRAINT command_receipt_environment_check;
ALTER TABLE platform_content.command_receipt ADD CONSTRAINT command_receipt_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_content.asset DROP CONSTRAINT asset_environment_check;
ALTER TABLE platform_content.asset ADD CONSTRAINT asset_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_release.candidate DROP CONSTRAINT candidate_environment_check;
ALTER TABLE platform_release.candidate ADD CONSTRAINT candidate_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_release.deployment DROP CONSTRAINT deployment_environment_check;
ALTER TABLE platform_release.deployment ADD CONSTRAINT deployment_environment_check CHECK (environment = 'TEST');
ALTER TABLE platform_release.channel DROP CONSTRAINT channel_environment_check;
ALTER TABLE platform_release.channel ADD CONSTRAINT channel_environment_check CHECK (environment = 'TEST');
