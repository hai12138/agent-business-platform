CREATE TABLE platform_content.instance_attachment_outbox (
    id uuid PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_instance_attachment_outbox BEFORE UPDATE OR DELETE
ON platform_content.instance_attachment_outbox FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.instance_attachment (
    id uuid PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    creator_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    business_version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    business_hash text NOT NULL CHECK (business_hash ~ '^[a-f0-9]{64}$'),
    file_id uuid NOT NULL,
    file_sha256 text NOT NULL,
    purpose text NOT NULL CHECK (length(purpose) BETWEEN 1 AND 500),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.instance_attachment_outbox(id) ON DELETE RESTRICT,
    UNIQUE (instance_id,file_id),
    UNIQUE (id,instance_id,creator_id),
    UNIQUE (id,instance_id),
    FOREIGN KEY (file_id,file_sha256) REFERENCES platform_content.file(id,sha256) ON DELETE RESTRICT
);
CREATE FUNCTION platform_content.instance_attachment_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_runtime.instances c
        JOIN platform_runtime.deployments d ON d.id=c.deployment_id
        WHERE c.id=NEW.instance_id AND c.business_id=NEW.business_id
        AND c.version_id=NEW.business_version_id AND d.version_id=c.version_id
        AND d.business_id=c.business_id AND d.snapshot_hash=NEW.business_hash
        AND d.environment='TEST' AND c.workflow_state NOT IN ('completed','cancelled')) OR NOT EXISTS (SELECT 1 FROM platform_content.file f
        WHERE f.id=NEW.file_id AND f.sha256=NEW.file_sha256 AND NOT f.disabled
        AND f.environment='TEST') THEN
        RAISE EXCEPTION 'attachment source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER instance_attachment_source BEFORE INSERT ON platform_content.instance_attachment
FOR EACH ROW EXECUTE FUNCTION platform_content.instance_attachment_source_guard();
CREATE TRIGGER immutable_instance_attachment BEFORE UPDATE OR DELETE
ON platform_content.instance_attachment FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.instance_attachment_removal (
    attachment_id uuid PRIMARY KEY,
    instance_id uuid NOT NULL,
    creator_id uuid NOT NULL,
    removed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.instance_attachment_outbox(id) ON DELETE RESTRICT,
    FOREIGN KEY (attachment_id,instance_id,creator_id)
      REFERENCES platform_content.instance_attachment(id,instance_id,creator_id) ON DELETE RESTRICT
);
CREATE TRIGGER immutable_instance_attachment_removal BEFORE UPDATE OR DELETE
ON platform_content.instance_attachment_removal FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_content.instance_attachment_receipt (
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    instance_id uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('attach','remove')),
    idempotency_key uuid NOT NULL,
    attachment_id uuid NOT NULL,
    accepted_revision integer NOT NULL CHECK (accepted_revision IN (1,2)),
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    event_id uuid NOT NULL REFERENCES platform_content.instance_attachment_outbox(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (actor_id,instance_id,operation,idempotency_key),
    FOREIGN KEY (attachment_id,instance_id)
      REFERENCES platform_content.instance_attachment(id,instance_id) ON DELETE RESTRICT,
    CHECK ((operation='attach' AND accepted_revision=1) OR (operation='remove' AND accepted_revision=2))
);
CREATE TRIGGER immutable_instance_attachment_receipt BEFORE UPDATE OR DELETE
ON platform_content.instance_attachment_receipt FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE FUNCTION platform_content.instance_removal_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_runtime.instances i WHERE i.id=NEW.instance_id
        AND i.workflow_state NOT IN ('completed','cancelled')) THEN
        RAISE EXCEPTION 'terminal instance attachment is read only' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER instance_removal_source BEFORE INSERT ON platform_content.instance_attachment_removal
FOR EACH ROW EXECUTE FUNCTION platform_content.instance_removal_guard();
