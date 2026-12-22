-- CR-CHANNEL-CLAWBOT 4.9: why a binding ended. 'rebound' = the same WeChat was bound to another platform account.
ALTER TABLE platform_channel_wechat.bindings
    ADD COLUMN unbound_reason text NULL CHECK (unbound_reason IN ('user', 'rebound'));
