CREATE TABLE platform_content.attachment_outbox (
    id uuid PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_attachment_outbox BEFORE UPDATE OR DELETE
ON platform_content.attachment_outbox FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.conversation_attachment (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    file_id uuid NOT NULL,
    file_sha256 text NOT NULL,
    purpose text NOT NULL CHECK (length(purpose) BETWEEN 1 AND 500),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.attachment_outbox(id) ON DELETE RESTRICT,
    UNIQUE (conversation_id,file_id),
    UNIQUE (id,conversation_id,owner_id),
    FOREIGN KEY (file_id,file_sha256) REFERENCES platform_content.file(id,sha256) ON DELETE RESTRICT
);
CREATE FUNCTION platform_content.attachment_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads c
        WHERE c.id=NEW.conversation_id AND c.owner_id=NEW.owner_id
        AND c.agent_version_id=NEW.agent_version_id AND c.agent_hash=NEW.agent_hash
        AND c.status='active') OR NOT EXISTS (SELECT 1 FROM platform_content.file f
        WHERE f.id=NEW.file_id AND f.sha256=NEW.file_sha256 AND NOT f.disabled
        AND f.environment='TEST') THEN
        RAISE EXCEPTION 'attachment source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER attachment_source BEFORE INSERT ON platform_content.conversation_attachment
FOR EACH ROW EXECUTE FUNCTION platform_content.attachment_source_guard();
CREATE TRIGGER immutable_conversation_attachment BEFORE UPDATE OR DELETE
ON platform_content.conversation_attachment FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.attachment_removal (
    attachment_id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    removed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.attachment_outbox(id) ON DELETE RESTRICT,
    FOREIGN KEY (attachment_id,conversation_id,owner_id)
      REFERENCES platform_content.conversation_attachment(id,conversation_id,owner_id) ON DELETE RESTRICT
);
CREATE TRIGGER immutable_attachment_removal BEFORE UPDATE OR DELETE
ON platform_content.attachment_removal FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.attachment_receipt (
    actor_id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('attach','remove')),
    idempotency_key uuid NOT NULL,
    attachment_id uuid NOT NULL,
    accepted_revision integer NOT NULL CHECK (accepted_revision IN (1,2)),
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    event_id uuid NOT NULL REFERENCES platform_content.attachment_outbox(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (actor_id,conversation_id,operation,idempotency_key),
    FOREIGN KEY (attachment_id,conversation_id,actor_id)
      REFERENCES platform_content.conversation_attachment(id,conversation_id,owner_id) ON DELETE RESTRICT,
    CHECK ((operation='attach' AND accepted_revision=1) OR (operation='remove' AND accepted_revision=2))
);
CREATE TRIGGER immutable_attachment_receipt BEFORE UPDATE OR DELETE
ON platform_content.attachment_receipt FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
