-- Stage E3a: per-model view schemas (qa_<id>) for 问数 models, created only through a definer
-- function that accepts nothing but qa_-prefixed names. The calling (writer) role gets USAGE and
-- CREATE; the named reader role gets USAGE only if it is already a reader of analytics_views.
CREATE FUNCTION analytics.create_qa_schema(name text, reader text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
    IF name IS NULL OR name !~ '^qa_[a-z0-9_]{1,40}$' THEN
        RAISE EXCEPTION 'qa schema name not allowed' USING ERRCODE = '42602';
    END IF;
    IF reader IS NULL OR reader !~ '^[a-z][a-z0-9_]{2,40}$'
       OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = reader)
       OR NOT has_schema_privilege(reader, 'analytics_views', 'USAGE') THEN
        RAISE EXCEPTION 'reader role not allowed' USING ERRCODE = '42602';
    END IF;
    EXECUTE format('CREATE SCHEMA IF NOT EXISTS %I', name);
    EXECUTE format('REVOKE ALL ON SCHEMA %I FROM PUBLIC', name);
    EXECUTE format('GRANT USAGE, CREATE ON SCHEMA %I TO %I', name, session_user);
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO %I', name, reader);
END $$;
REVOKE ALL ON FUNCTION analytics.create_qa_schema(text, text) FROM PUBLIC;

DO $$
DECLARE writer text;
BEGIN
    FOR writer IN
        SELECT DISTINCT grantee FROM information_schema.table_privileges
        WHERE table_schema = 'analytics' AND table_name = 'process_instance'
          AND privilege_type = 'INSERT' AND grantee <> current_user AND grantee <> 'PUBLIC'
    LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION analytics.create_qa_schema(text, text) TO %I', writer);
    END LOOP;
END $$;
