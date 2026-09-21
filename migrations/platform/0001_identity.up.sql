CREATE SCHEMA IF NOT EXISTS platform_identity;

CREATE TABLE platform_identity.platform_users (
    id UUID PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('enabled', 'disabled')),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE platform_identity.identity_providers (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> ''),
    issuer TEXT NOT NULL UNIQUE CHECK (btrim(issuer) <> ''),
    status TEXT NOT NULL CHECK (status IN ('enabled', 'disabled')),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE platform_identity.identity_bindings (
    id UUID PRIMARY KEY,
    platform_user_id UUID NOT NULL
        REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    identity_provider_id UUID NOT NULL
        REFERENCES platform_identity.identity_providers(id) ON DELETE RESTRICT,
    subject TEXT NOT NULL CHECK (btrim(subject) <> ''),
    status TEXT NOT NULL CHECK (status IN ('enabled', 'unbound')),
    created_at TIMESTAMPTZ NOT NULL,
    unbound_at TIMESTAMPTZ NULL,
    CHECK (
        (status = 'enabled' AND unbound_at IS NULL)
        OR (status = 'unbound' AND unbound_at IS NOT NULL)
    )
);

CREATE UNIQUE INDEX identity_bindings_active_provider_subject_uq
    ON platform_identity.identity_bindings(identity_provider_id, subject)
    WHERE status = 'enabled';

CREATE INDEX identity_bindings_platform_user_idx
    ON platform_identity.identity_bindings(platform_user_id);

CREATE TABLE platform_identity.service_identities (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    status TEXT NOT NULL CHECK (status IN ('enabled', 'disabled')),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
