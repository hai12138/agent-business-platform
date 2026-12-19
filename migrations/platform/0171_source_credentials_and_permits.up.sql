-- Source credentials entered in the page (AES-GCM, own master key) and network permits pinned by an
-- administrator. Both keep an immutable event history; secrets are never stored in clear.
CREATE TABLE platform_integration.credentials (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 160),
    kind text NOT NULL CHECK (kind IN ('database_password', 'bearer', 'api_key', 'basic')),
    source_id uuid REFERENCES platform_integration.sources (id) ON DELETE RESTRICT,
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    key_id uuid NOT NULL,
    nonce bytea NOT NULL CHECK (length(nonce) = 12),
    ciphertext bytea NOT NULL CHECK (length(ciphertext) BETWEEN 17 AND 8192),
    public_hint jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(public_hint) = 'object'),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX credentials_source_idx ON platform_integration.credentials (source_id);
CREATE TABLE platform_integration.credential_events (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    credential_id uuid NOT NULL,
    source_id uuid,
    action text NOT NULL CHECK (action IN ('created', 'replaced', 'revealed')),
    revision integer NOT NULL,
    actor_id uuid NOT NULL,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE platform_integration.network_permits (
    id uuid PRIMARY KEY,
    source_id uuid NOT NULL REFERENCES platform_integration.sources (id) ON DELETE RESTRICT,
    host text NOT NULL CHECK (host ~ '^[A-Za-z0-9.:-]{1,253}$'),
    port integer NOT NULL CHECK (port BETWEEN 1 AND 65535),
    database text CHECK (database IS NULL OR database ~ '^[A-Za-z_][A-Za-z0-9_$]{0,63}$'),
    addresses text[] NOT NULL CHECK (cardinality(addresses) BETWEEN 1 AND 20),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    resolved_at timestamptz NOT NULL DEFAULT now(),
    created_by uuid NOT NULL,
    UNIQUE (source_id, host, port, database)
);
CREATE TABLE platform_integration.network_permit_events (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    permit_id uuid NOT NULL,
    source_id uuid NOT NULL,
    action text NOT NULL CHECK (action IN ('pinned', 'resolved_again')),
    host text NOT NULL,
    port integer NOT NULL,
    addresses text[] NOT NULL,
    actor_id uuid NOT NULL,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE FUNCTION platform_integration.reject_event_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'integration event history is immutable' USING ERRCODE = 'P1004'; END; $$;
CREATE TRIGGER credential_events_immutable BEFORE UPDATE OR DELETE ON platform_integration.credential_events
    FOR EACH ROW EXECUTE FUNCTION platform_integration.reject_event_change();
CREATE TRIGGER network_permit_events_immutable BEFORE UPDATE OR DELETE ON platform_integration.network_permit_events
    FOR EACH ROW EXECUTE FUNCTION platform_integration.reject_event_change();
