-- External visitors (CR-EXTERNAL-VISITOR): a visitor is an anonymous person with a signed cookie; the
-- platform keeps one system "visitor" platform user per tenant as the owner of visitor conversations.
-- The system user has no identity binding (it cannot log in), no grant, and is listed nowhere.
CREATE SCHEMA IF NOT EXISTS platform_visitor;

-- ## visitor tables
CREATE TABLE platform_visitor.system_users (
    tenant_id uuid PRIMARY KEY,
    platform_user_id uuid NOT NULL UNIQUE
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE platform_visitor.visitors (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    ip_hash text NOT NULL CHECK (ip_hash ~ '^[a-f0-9]{64}$')
);
CREATE INDEX visitors_last_seen ON platform_visitor.visitors (last_seen_at);
CREATE TABLE platform_visitor.conversations (
    visitor_id uuid NOT NULL REFERENCES platform_visitor.visitors(id) ON DELETE RESTRICT,
    conversation_id uuid NOT NULL UNIQUE,
    link_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX visitor_conversations_visitor ON platform_visitor.conversations (visitor_id, created_at);
CREATE INDEX visitor_conversations_created ON platform_visitor.conversations (created_at);

-- ## knowledge base "public" attribute
ALTER TABLE platform_content.asset ADD COLUMN public boolean NOT NULL DEFAULT false;
