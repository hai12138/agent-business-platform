-- Stage E2a: storage of synced external datasets. One schema per data source (ext_<id>), created
-- only through a definer function that accepts nothing but ext_-prefixed names; the calling
-- (writer) role gets USAGE/CREATE on that schema only. The reader role gets nothing.
CREATE TABLE analytics.ext_tables (
    dataset_id uuid PRIMARY KEY,
    schema_name text NOT NULL CHECK (schema_name ~ '^ext_[a-z0-9_]{1,40}$'),
    table_name text NOT NULL CHECK (table_name ~ '^[a-z][a-z0-9_]{0,62}$'),
    dataset_revision integer NOT NULL CHECK (dataset_revision >= 1),
    columns jsonb NOT NULL CHECK (jsonb_typeof(columns) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (schema_name, table_name)
);

CREATE FUNCTION analytics.create_ext_schema(name text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
    IF name IS NULL OR name !~ '^ext_[a-z0-9_]{1,40}$' THEN
        RAISE EXCEPTION 'external schema name not allowed' USING ERRCODE = '42602';
    END IF;
    EXECUTE format('CREATE SCHEMA IF NOT EXISTS %I', name);
    EXECUTE format('REVOKE ALL ON SCHEMA %I FROM PUBLIC', name);
    EXECUTE format('GRANT USAGE, CREATE ON SCHEMA %I TO %I', name, session_user);
END $$;
REVOKE ALL ON FUNCTION analytics.create_ext_schema(text) FROM PUBLIC;

-- The writer role is whoever may already write the projection tables (apply_roles also repeats this).
DO $$
DECLARE writer text;
BEGIN
    FOR writer IN
        SELECT DISTINCT grantee FROM information_schema.table_privileges
        WHERE table_schema = 'analytics' AND table_name = 'process_instance'
          AND privilege_type = 'INSERT' AND grantee <> current_user AND grantee <> 'PUBLIC'
    LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION analytics.create_ext_schema(text) TO %I', writer);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON analytics.ext_tables TO %I', writer);
    END LOOP;
END $$;
