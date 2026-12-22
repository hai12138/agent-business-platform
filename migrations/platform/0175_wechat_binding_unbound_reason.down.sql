-- Fixture / rollback: the reason of ended bindings is only an explanation and is dropped.
ALTER TABLE platform_channel_wechat.bindings DROP COLUMN IF EXISTS unbound_reason;
