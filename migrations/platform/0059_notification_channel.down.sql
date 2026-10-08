-- Disposable fixtures only. RESTRICT defaults preserve unknown dependents atomically.
ALTER TABLE platform_channel.channel DROP CONSTRAINT channel_current_revision;
DROP TABLE platform_channel.channel_version;
DROP TABLE platform_channel.channel_receipt;
DROP TABLE platform_channel.outbox;
DROP TABLE platform_channel.channel_revision;
DROP TABLE platform_channel.channel;
DROP FUNCTION platform_channel.atomic_command_guard();
DROP FUNCTION platform_channel.version_guard();
DROP FUNCTION platform_channel.receipt_guard();
DROP FUNCTION platform_channel.event_guard();
DROP FUNCTION platform_channel.revision_guard();
DROP FUNCTION platform_channel.channel_guard();
DROP FUNCTION platform_channel.immutable();
DROP SCHEMA platform_channel;
