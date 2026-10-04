CREATE TABLE platform_content.asset (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    revision integer NOT NULL CHECK (revision > 0),
    disabled boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT
);
CREATE TABLE platform_content.asset_revision (
    asset_id uuid NOT NULL REFERENCES platform_content.asset(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision > 0),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 160),
    description text NOT NULL CHECK (length(description) <= 4000),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    reason text NOT NULL CHECK (length(reason) BETWEEN 1 AND 2000),
    event_id uuid NOT NULL REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
    source_count integer NOT NULL CHECK(source_count BETWEEN 0 AND 20),
    PRIMARY KEY (asset_id,revision),
    UNIQUE(asset_id,revision,source_count)
);
ALTER TABLE platform_content.asset ADD CONSTRAINT exact_current_revision
FOREIGN KEY (id,revision) REFERENCES platform_content.asset_revision(asset_id,revision)
ON DELETE RESTRICT DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE platform_content.source (
    id uuid NOT NULL UNIQUE,
    asset_id uuid NOT NULL,
    revision integer NOT NULL,
    position integer NOT NULL CHECK (position BETWEEN 0 AND 19),
    file_id uuid NOT NULL,
    sha256 text NOT NULL,
    label text NOT NULL CHECK (length(label) BETWEEN 1 AND 160),
    PRIMARY KEY (asset_id,revision,position),
    UNIQUE (asset_id,revision,file_id),
    FOREIGN KEY (asset_id,revision) REFERENCES platform_content.asset_revision(asset_id,revision)
      ON DELETE RESTRICT,
    FOREIGN KEY (file_id,sha256) REFERENCES platform_content.file(id,sha256) ON DELETE RESTRICT
);
CREATE TRIGGER immutable_revision BEFORE UPDATE OR DELETE ON platform_content.asset_revision
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE TRIGGER immutable_source BEFORE UPDATE OR DELETE ON platform_content.source
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE FUNCTION platform_content.source_insert_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE expected integer; actual integer;
BEGIN
    SELECT source_count INTO expected FROM platform_content.asset_revision
      WHERE asset_id=NEW.asset_id AND revision=NEW.revision;
    SELECT count(*) INTO actual FROM platform_content.source
      WHERE asset_id=NEW.asset_id AND revision=NEW.revision;
    IF expected IS NULL OR actual <> expected
    THEN RAISE EXCEPTION 'sealed source revision'; END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER guard_source_insert AFTER INSERT ON platform_content.source
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION platform_content.source_insert_guard();
CREATE CONSTRAINT TRIGGER guard_revision_sources AFTER INSERT ON platform_content.asset_revision
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION platform_content.source_insert_guard();
CREATE FUNCTION platform_content.asset_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'retained asset'; END IF;
    IF NEW.id <> OLD.id OR NEW.owner_id <> OLD.owner_id OR NEW.environment <> OLD.environment
       OR NEW.created_at <> OLD.created_at OR OLD.disabled
       OR NEW.event_id = OLD.event_id
       OR NOT ((NEW.revision = OLD.revision+1 AND NOT NEW.disabled)
            OR (NEW.revision = OLD.revision AND NEW.disabled))
    THEN RAISE EXCEPTION 'invalid asset transition'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_asset BEFORE UPDATE OR DELETE ON platform_content.asset
FOR EACH ROW EXECUTE FUNCTION platform_content.asset_guard();
