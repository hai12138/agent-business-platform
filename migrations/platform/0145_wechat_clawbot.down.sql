-- Refuses while any binding, login attempt or message exists (credentials and the message log are
-- evidence and are not discarded by a rollback).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_channel_wechat.bindings)
       OR EXISTS (SELECT 1 FROM platform_channel_wechat.login_attempts)
       OR EXISTS (SELECT 1 FROM platform_channel_wechat.messages) THEN
        RAISE EXCEPTION 'wechat clawbot rows exist';
    END IF;
END $$;
DROP TABLE platform_channel_wechat.messages;
DROP TABLE platform_channel_wechat.poll_state;
DROP TABLE platform_channel_wechat.login_attempts;
DROP TABLE platform_channel_wechat.bindings;
DROP SCHEMA platform_channel_wechat;
