-- Run only in a NEW disposable database after 0001, 0048 and 0069. All facts synthetic.
CREATE FUNCTION pg_temp.write_revision(target uuid, expected bigint, disabled_value boolean,
    event_operation text, change_config boolean DEFAULT false) RETURNS void
LANGUAGE plpgsql AS $$ DECLARE
    old_revision record; payload jsonb; stamp timestamptz := clock_timestamp();
    actor uuid := 'a8810000-0000-4000-8000-000000000090';
    trace uuid := 'a8810000-0000-4000-8000-000000000091';
    event_id uuid := gen_random_uuid();
BEGIN
    SELECT * INTO old_revision FROM platform_model_governance.registry_revision
        WHERE aggregate_id=target AND revision=expected;
    UPDATE platform_model_governance.registry SET revision=expected+1,
        disabled=disabled_value, updated_at=stamp WHERE id=target AND revision=expected;
    IF NOT FOUND THEN RAISE EXCEPTION 'stale CAS' USING ERRCODE='40001'; END IF;
    payload := old_revision.configuration;
    IF change_config THEN payload := payload || '{"name":"unapproved change"}'::jsonb; END IF;
    INSERT INTO platform_model_governance.registry_revision
        VALUES(target,expected+1,payload,old_revision.digest,actor,trace,'synthetic transition',stamp);
    IF event_operation IS NOT NULL THEN
        INSERT INTO platform_model_governance.outbox
            (id,aggregate_type,aggregate_id,revision,operation,actor_id,trace_id,occurred_at,payload)
        VALUES(event_id,'registry',target,expected+1,event_operation,actor,trace,stamp,
            jsonb_build_object('schema','model-governance.v1','id',event_id,
                'aggregate_type','registry','aggregate_id',target,'revision',expected+1,
                'operation',event_operation,'actor_id',actor,'trace_id',trace));
    END IF;
    SET CONSTRAINTS ALL IMMEDIATE;
END; $$;
INSERT INTO platform_identity.platform_users VALUES
    ('a8810000-0000-4000-8000-000000000090','enabled',now(),now());
DO $$ DECLARE
    target uuid; actor uuid := 'a8810000-0000-4000-8000-000000000090';
    trace uuid := 'a8810000-0000-4000-8000-000000000091'; event_id uuid; env text;
BEGIN
    FOR n IN 1..2 LOOP
        env := CASE WHEN n=1 THEN 'TEST' ELSE 'PROD' END;
        target := ('a8810000-0000-4000-8000-00000000000'||n)::uuid;
        event_id := gen_random_uuid();
        INSERT INTO platform_model_governance.registry
            VALUES(target,1,env,false,actor,now(),now());
        INSERT INTO platform_model_governance.registry_revision
            VALUES(target,1,jsonb_build_object('name','synthetic','environment',env),repeat('a',64),actor,trace,'synthetic create',now());
        INSERT INTO platform_model_governance.outbox
            (id,aggregate_type,aggregate_id,revision,operation,actor_id,trace_id,occurred_at,payload)
        VALUES(event_id,'registry',target,1,'registry.created',actor,trace,now(),
            jsonb_build_object('schema','model-governance.v1','id',event_id,'aggregate_type','registry',
                'aggregate_id',target,'revision',1,'operation','registry.created','actor_id',actor,'trace_id',trace));
    END LOOP;
END; $$;
SELECT pg_temp.write_revision('a8810000-0000-4000-8000-000000000001',1,true,'registry.disabled');
SELECT pg_temp.write_revision('a8810000-0000-4000-8000-000000000002',1,true,'registry.disabled');
DO $$ DECLARE target uuid := 'a8810000-0000-4000-8000-000000000001'; BEGIN
    BEGIN
        PERFORM pg_temp.write_revision(target,2,false,'registry.revised');
        RAISE EXCEPTION 'invalid event accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        PERFORM pg_temp.write_revision(target,2,false,'registry.enabled',true);
        RAISE EXCEPTION 'changed config accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        PERFORM pg_temp.write_revision(target,2,false,NULL);
        RAISE EXCEPTION 'missing event accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        PERFORM pg_temp.write_revision('a8810000-0000-4000-8000-000000000002',2,false,'registry.enabled');
        RAISE EXCEPTION 'PROD accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        PERFORM pg_temp.write_revision(target,1,false,'registry.enabled');
        RAISE EXCEPTION 'stale CAS accepted';
    EXCEPTION WHEN serialization_failure THEN NULL; END;
    IF (SELECT revision FROM platform_model_governance.registry WHERE id=target)<>2
        OR (SELECT count(*) FROM platform_model_governance.outbox)<>4 THEN
        RAISE EXCEPTION 'failed write left partial state';
    END IF;
END; $$;
-- Ordinary metadata revision preserves disabled; explicit enable adds exactly one revision/event.
SELECT pg_temp.write_revision('a8810000-0000-4000-8000-000000000001',2,true,'registry.revised');
SELECT pg_temp.write_revision('a8810000-0000-4000-8000-000000000001',3,false,'registry.enabled');
DO $$ DECLARE target uuid := 'a8810000-0000-4000-8000-000000000001'; BEGIN
    BEGIN
        PERFORM pg_temp.write_revision(target,4,false,'registry.enabled');
        RAISE EXCEPTION 'no-op enable accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        UPDATE platform_model_governance.registry_revision SET reason='tampered' WHERE aggregate_id=target;
        RAISE EXCEPTION 'history mutable';
    EXCEPTION WHEN check_violation THEN NULL; END;
    IF (SELECT disabled OR revision<>4 FROM platform_model_governance.registry WHERE id=target)
        OR (SELECT count(*) FROM platform_model_governance.outbox)<>6
        OR (SELECT count(DISTINCT configuration) FROM platform_model_governance.registry_revision WHERE aggregate_id=target)<>1 THEN
        RAISE EXCEPTION 'exact transition failed';
    END IF;
END; $$;
SELECT 'PASS: TEST enable, CAS, atomic event, no-op, immutable history, PROD and implicit reversal rejection';
