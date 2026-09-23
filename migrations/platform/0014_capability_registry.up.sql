CREATE SCHEMA IF NOT EXISTS platform_capability;

CREATE TABLE IF NOT EXISTS platform_capability.catalog (
    id uuid NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    revision integer NOT NULL CHECK (revision > 0),
    state text NOT NULL CHECK (state IN
      ('Detected', 'Candidate', 'Review', 'Test', 'Published', 'Disabled', 'Deprecated')),
    published_at timestamptz,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    PRIMARY KEY (id, version),
    CHECK (payload->>'id' = id::text AND (payload->>'version')::integer = version
      AND (payload->>'revision')::integer = revision AND payload->>'state' = state),
    CHECK ((published_at IS NULL) = (payload->>'published_at' IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS capability_one_candidate ON platform_capability.catalog(id)
WHERE published_at IS NULL;

CREATE TABLE IF NOT EXISTS platform_capability.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    capability_id uuid NOT NULL,
    version integer NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    FOREIGN KEY (capability_id, version) REFERENCES platform_capability.catalog(id, version)
      ON DELETE RESTRICT
);

CREATE OR REPLACE FUNCTION platform_capability.guard_catalog() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' THEN
        RAISE EXCEPTION 'capability history is immutable' USING ERRCODE = 'P1004';
    END IF;
    IF NEW.id <> OLD.id OR NEW.version <> OLD.version OR NEW.revision <> OLD.revision + 1
       OR NEW.payload->'source_id' IS DISTINCT FROM OLD.payload->'source_id'
       OR NEW.payload->'kind' IS DISTINCT FROM OLD.payload->'kind'
       OR NEW.payload->'created_at' IS DISTINCT FROM OLD.payload->'created_at' THEN
        RAISE EXCEPTION 'capability identity is immutable' USING ERRCODE = 'P1004';
    END IF;
    IF OLD.published_at IS NOT NULL AND (
       NEW.published_at IS DISTINCT FROM OLD.published_at
       OR (NEW.payload - ARRAY['state','revision','updated_at']) IS DISTINCT FROM
          (OLD.payload - ARRAY['state','revision','updated_at'])
       OR NOT ((OLD.state = 'Published' AND NEW.state IN ('Deprecated', 'Disabled'))
            OR (OLD.state = 'Deprecated' AND NEW.state = 'Disabled'))) THEN
        RAISE EXCEPTION 'published capability is immutable' USING ERRCODE = 'P1004';
    END IF;
    RETURN NEW;
END; $$;

CREATE OR REPLACE FUNCTION platform_capability.reject_event_change() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
    RAISE EXCEPTION 'capability event is immutable' USING ERRCODE = 'P1004';
END; $$;
CREATE OR REPLACE TRIGGER guard_catalog BEFORE UPDATE OR DELETE ON platform_capability.catalog
FOR EACH ROW EXECUTE FUNCTION platform_capability.guard_catalog();
CREATE OR REPLACE TRIGGER guard_catalog_truncate BEFORE TRUNCATE ON platform_capability.catalog
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability.guard_catalog();
CREATE OR REPLACE TRIGGER immutable_outbox BEFORE UPDATE OR DELETE ON platform_capability.outbox
FOR EACH ROW EXECUTE FUNCTION platform_capability.reject_event_change();
CREATE OR REPLACE TRIGGER immutable_outbox_truncate BEFORE TRUNCATE ON platform_capability.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_capability.reject_event_change();
