-- Disposable fixtures only. RESTRICT defaults preserve unknown dependents atomically.
ALTER TABLE platform_plugins.manifest DROP CONSTRAINT manifest_current_revision;
DROP TABLE platform_plugins.manifest_version;
DROP TABLE platform_plugins.manifest_receipt;
DROP TABLE platform_plugins.outbox;
DROP TABLE platform_plugins.manifest_revision;
DROP TABLE platform_plugins.manifest;
DROP FUNCTION platform_plugins.atomic_command_guard();
DROP FUNCTION platform_plugins.version_guard();
DROP FUNCTION platform_plugins.receipt_guard();
DROP FUNCTION platform_plugins.event_guard();
DROP FUNCTION platform_plugins.revision_guard();
DROP FUNCTION platform_plugins.manifest_guard();
DROP FUNCTION platform_plugins.immutable();
DROP SCHEMA platform_plugins;
