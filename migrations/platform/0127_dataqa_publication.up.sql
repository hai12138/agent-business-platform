-- Stage E3a: publication of a frozen 问数 model version (a 问数能力) and the generated view set
-- (analytics-side qa_ schema) of each version. The model content itself lives in the business
-- draft/version snapshots; nothing here is a business-data copy.
CREATE SCHEMA platform_dataqa;

CREATE TABLE platform_dataqa.publication (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    version_id uuid NOT NULL REFERENCES platform_business.versions (id),
    kind text NOT NULL DEFAULT 'data_qa_capability' CHECK (kind = 'data_qa_capability'),
    published_by uuid NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(),
    retired_at timestamptz NULL,
    UNIQUE (business_id, version_id)
);
CREATE UNIQUE INDEX publication_one_active_idx ON platform_dataqa.publication (business_id)
    WHERE retired_at IS NULL;

CREATE TABLE platform_dataqa.view_set (
    version_id uuid PRIMARY KEY REFERENCES platform_business.versions (id),
    schema_name text NOT NULL CHECK (schema_name ~ '^qa_[a-z0-9_]{1,40}$'),
    columns jsonb NOT NULL CHECK (jsonb_typeof(columns) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION platform_dataqa.immutable_publication() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'publications are never deleted' USING ERRCODE = '23514';
    END IF;
    IF (NEW.id, NEW.business_id, NEW.version_id, NEW.kind, NEW.published_by, NEW.published_at)
       IS DISTINCT FROM
       (OLD.id, OLD.business_id, OLD.version_id, OLD.kind, OLD.published_by, OLD.published_at)
       OR (OLD.retired_at IS NOT NULL AND NEW.retired_at IS DISTINCT FROM OLD.retired_at) THEN
        RAISE EXCEPTION 'a publication only changes by being retired' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER publication_guard BEFORE UPDATE OR DELETE ON platform_dataqa.publication
    FOR EACH ROW EXECUTE FUNCTION platform_dataqa.immutable_publication();
