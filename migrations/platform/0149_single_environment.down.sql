-- Restores the original dual-environment checks (the value PROD was never stored).
ALTER TABLE platform_integration.bindings DROP CONSTRAINT bindings_environment_check;
ALTER TABLE platform_integration.bindings ADD CONSTRAINT bindings_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_model_governance.registry DROP CONSTRAINT registry_environment_check;
ALTER TABLE platform_model_governance.registry ADD CONSTRAINT registry_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_model_governance.policy DROP CONSTRAINT policy_environment_check;
ALTER TABLE platform_model_governance.policy ADD CONSTRAINT policy_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_content.file DROP CONSTRAINT file_environment_check;
ALTER TABLE platform_content.file ADD CONSTRAINT file_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_content.command_receipt DROP CONSTRAINT command_receipt_environment_check;
ALTER TABLE platform_content.command_receipt ADD CONSTRAINT command_receipt_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_content.asset DROP CONSTRAINT asset_environment_check;
ALTER TABLE platform_content.asset ADD CONSTRAINT asset_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_release.candidate DROP CONSTRAINT candidate_environment_check;
ALTER TABLE platform_release.candidate ADD CONSTRAINT candidate_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_release.deployment DROP CONSTRAINT deployment_environment_check;
ALTER TABLE platform_release.deployment ADD CONSTRAINT deployment_environment_check CHECK (environment IN ('TEST', 'PROD'));
ALTER TABLE platform_release.channel DROP CONSTRAINT channel_environment_check;
ALTER TABLE platform_release.channel ADD CONSTRAINT channel_environment_check CHECK (environment IN ('TEST', 'PROD'));
