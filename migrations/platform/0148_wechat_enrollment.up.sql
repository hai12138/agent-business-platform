-- WeChat ClawBot enrollment links (开通码): an administrator's link to an agent; only the SHA-256
-- of the code is stored. The link grants nothing by itself: login, audience and selectability decide.
CREATE TABLE platform_channel_wechat.enrollment_links (
    id uuid PRIMARY KEY,
    tenant_id uuid NULL,
    agent_id uuid NOT NULL,
    code_hash text NOT NULL UNIQUE CHECK (code_hash ~ '^[a-f0-9]{64}$'),
    created_by uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    uses integer NOT NULL DEFAULT 0 CHECK (uses >= 0)
);
CREATE INDEX enrollment_links_agent ON platform_channel_wechat.enrollment_links (agent_id, created_at DESC);
ALTER TABLE platform_channel_wechat.login_attempts ADD COLUMN enrollment_link_id uuid NULL
    REFERENCES platform_channel_wechat.enrollment_links(id) ON DELETE RESTRICT;
