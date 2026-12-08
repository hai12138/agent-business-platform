-- WeChat ClawBot 2b: the channel value `wechat` for release channels and runtime conversations,
-- the per-binding conversation bridge, and the conversation/turn link on logged messages. Only the
-- channel sets of the two CHECKs change; the TEST-run and analyst channel checks stay web/h5.
ALTER TABLE platform_conversation.heads DROP CONSTRAINT heads_channel_check;
ALTER TABLE platform_conversation.heads ADD CONSTRAINT heads_channel_check
    CHECK (channel IN ('web','h5','wechat'));
ALTER TABLE platform_release.channel DROP CONSTRAINT channel_kind_check;
ALTER TABLE platform_release.channel ADD CONSTRAINT channel_kind_check
    CHECK (kind IN ('web','h5','wechat','wecom','feishu','api'));

CREATE TABLE platform_channel_wechat.conversations (
    binding_id uuid NOT NULL REFERENCES platform_channel_wechat.bindings(id) ON DELETE RESTRICT,
    agent_id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160),
    pending_offer_id uuid NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (binding_id, agent_id)
);

ALTER TABLE platform_channel_wechat.messages
    ADD COLUMN conversation_id uuid NULL,
    ADD COLUMN turn_id uuid NULL;
