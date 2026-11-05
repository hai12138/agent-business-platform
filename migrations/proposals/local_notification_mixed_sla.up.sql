-- L05: compare the exact notification subset in mixed v5 versions.
-- All original version/snapshot/deployment guards remain. No existing rows change.
CREATE OR REPLACE FUNCTION platform_plugins.runtime_activation_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d record; v record; BEGIN
    SELECT * INTO d FROM platform_runtime.deployments WHERE id=NEW.deployment_id;
    SELECT * INTO v FROM platform_business.versions WHERE id=NEW.version_id;
    IF d.id IS NULL OR v.id IS NULL OR d.business_id<>NEW.business_id OR d.version_id<>NEW.version_id
        OR d.definition_id IS NULL OR d.engine_deployment_id IS NULL OR d.environment<>'TEST'
        OR v.business_id<>NEW.business_id OR d.snapshot_hash<>v.hash
        OR NEW.payload->>'snapshot_hash' IS DISTINCT FROM v.hash
        OR v.snapshot->'blueprint'->>'schema_version' IS DISTINCT FROM '5'
        OR (SELECT jsonb_agg(b->'binding' ORDER BY n) FROM jsonb_array_elements(NEW.payload->'bindings') WITH ORDINALITY x(b,n))
            IS DISTINCT FROM (SELECT jsonb_agg(binding ORDER BY ordinal)
                FROM jsonb_array_elements(v.snapshot->'blueprint'->'plugin_runtime'->'bindings')
                WITH ORDINALITY x(binding,ordinal) WHERE binding->>'mechanism'='notification') THEN
        RAISE EXCEPTION 'notification activation source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
