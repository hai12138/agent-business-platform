-- Refuses while a wechat conversation, a wechat release channel or a bridge row exists (they are
-- evidence); otherwise restores the original channel sets.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_conversation.heads WHERE channel = 'wechat')
       OR EXISTS (SELECT 1 FROM platform_release.channel WHERE kind = 'wechat')
       OR EXISTS (SELECT 1 FROM platform_channel_wechat.conversations)
       OR EXISTS (SELECT 1 FROM platform_channel_wechat.messages
                  WHERE conversation_id IS NOT NULL OR turn_id IS NOT NULL) THEN
        RAISE EXCEPTION 'wechat channel rows exist';
    END IF;
END $$;
ALTER TABLE platform_channel_wechat.messages DROP COLUMN turn_id, DROP COLUMN conversation_id;
DROP TABLE platform_channel_wechat.conversations;
ALTER TABLE platform_release.channel DROP CONSTRAINT channel_kind_check;
ALTER TABLE platform_release.channel ADD CONSTRAINT channel_kind_check
    CHECK (kind IN ('web','h5','wecom','feishu','api'));
ALTER TABLE platform_conversation.heads DROP CONSTRAINT heads_channel_check;
ALTER TABLE platform_conversation.heads ADD CONSTRAINT heads_channel_check
    CHECK (channel IN ('web','h5'));
