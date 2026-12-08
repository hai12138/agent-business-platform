-- WeChat ClawBot channel (CR-CHANNEL-CLAWBOT): one binding per person, login attempts, receive
-- state per binding and the message log. Credentials, QR codes and context tokens are AES-256-GCM
-- ciphertexts (nonce + key id beside them); nothing here stores a token in plaintext.
CREATE SCHEMA IF NOT EXISTS platform_channel_wechat;

CREATE TABLE platform_channel_wechat.bindings (
    id uuid PRIMARY KEY,
    platform_user_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    ilink_bot_id text NOT NULL CHECK (char_length(ilink_bot_id) BETWEEN 1 AND 256),
    ilink_user_id text NOT NULL CHECK (char_length(ilink_user_id) BETWEEN 1 AND 256),
    base_url text NOT NULL CHECK (base_url ~ '^https?://[^/@?#]+$'),
    token_ciphertext bytea NOT NULL,
    token_nonce bytea NOT NULL CHECK (octet_length(token_nonce) = 12),
    token_key_id uuid NOT NULL,
    current_agent_id uuid NULL,
    state text NOT NULL CHECK (state IN ('active', 'unbound')),
    created_at timestamptz NOT NULL DEFAULT now(),
    unbound_at timestamptz NULL,
    CHECK ((state = 'unbound') = (unbound_at IS NOT NULL))
);
CREATE UNIQUE INDEX wechat_binding_active_user ON platform_channel_wechat.bindings (platform_user_id)
    WHERE state = 'active';
CREATE UNIQUE INDEX wechat_binding_active_bot ON platform_channel_wechat.bindings (ilink_bot_id)
    WHERE state = 'active';

CREATE TABLE platform_channel_wechat.login_attempts (
    id uuid PRIMARY KEY,
    platform_user_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    qrcode_ciphertext bytea NOT NULL,
    qrcode_nonce bytea NOT NULL CHECK (octet_length(qrcode_nonce) = 12),
    qrcode_key_id uuid NOT NULL,
    host text NOT NULL,
    state text NOT NULL CHECK (state IN ('open', 'confirmed', 'binded_redirect', 'failed', 'expired', 'superseded')),
    refreshes integer NOT NULL DEFAULT 0 CHECK (refreshes BETWEEN 0 AND 3),
    needs_verify_code boolean NOT NULL DEFAULT false,
    error_code text NULL,
    binding_id uuid NULL REFERENCES platform_channel_wechat.bindings(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);
CREATE UNIQUE INDEX wechat_login_open_user ON platform_channel_wechat.login_attempts (platform_user_id)
    WHERE state = 'open';

CREATE TABLE platform_channel_wechat.poll_state (
    binding_id uuid PRIMARY KEY REFERENCES platform_channel_wechat.bindings(id) ON DELETE RESTRICT,
    cursor text NOT NULL DEFAULT '',
    context_ciphertext bytea NULL,
    context_nonce bytea NULL,
    context_key_id uuid NULL,
    context_from_user_id text NULL,
    context_at timestamptz NULL,
    paused_until timestamptz NULL,
    last_error_code text NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((context_ciphertext IS NULL) = (context_nonce IS NULL)
        AND (context_ciphertext IS NULL) = (context_key_id IS NULL))
);

CREATE TABLE platform_channel_wechat.messages (
    id uuid PRIMARY KEY,
    binding_id uuid NOT NULL REFERENCES platform_channel_wechat.bindings(id) ON DELETE RESTRICT,
    direction text NOT NULL CHECK (direction IN ('in', 'out')),
    external_message_id text NULL,
    client_id text NULL,
    kind text NOT NULL CHECK (kind IN ('text', 'voice', 'image', 'file', 'video', 'control', 'other')),
    text text NOT NULL DEFAULT '' CHECK (char_length(text) <= 16000),
    status text NOT NULL CHECK (status IN ('received', 'ignored', 'sent', 'failed')),
    error_code text NULL,
    sent_tokenless boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((direction = 'in') = (external_message_id IS NOT NULL))
);
CREATE UNIQUE INDEX wechat_message_inbound_once ON platform_channel_wechat.messages (binding_id, external_message_id)
    WHERE direction = 'in';
CREATE INDEX wechat_message_binding_time ON platform_channel_wechat.messages (binding_id, created_at);
