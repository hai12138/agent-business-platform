DO $migration$
DECLARE
    source text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    changed text := source;
    anchors text[][] := ARRAY[
        ARRAY[$a1$            OR (NEW.source='analyst_job' AND p.payload->>'scope'='business'
                AND p.payload->>'business_id'=NEW.business_id::text
                AND NOT platform_provider_execution.is_auto_business_policy(p.id,p.revision,p.payload))) LOOP$a1$,
              $b1$            OR (NEW.source='analyst_job' AND p.payload->>'scope'='business'
                AND p.payload->>'business_id'=NEW.business_id::text)) LOOP$b1$],
        ARRAY[$a2$    IF NOT platform_allow
        OR egress_count<>$a2$,
              $b2$    IF NOT platform_allow OR (NEW.source='analyst_job' AND NOT business_allow)
        OR egress_count<>$b2$]
    ];
    hits integer;
BEGIN
    FOR n IN 1..array_length(anchors, 1) LOOP
        hits := (length(changed) - length(replace(changed, anchors[n][1], ''))) / length(anchors[n][1]);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'source_guard egress block differs (anchor %)', n;
        END IF;
        changed := replace(changed, anchors[n][1], anchors[n][2]);
    END LOOP;
    EXECUTE changed;
END
$migration$;
DROP FUNCTION platform_provider_execution.is_auto_business_policy(uuid, integer, jsonb);
DROP FUNCTION platform_provider_execution.uuid5_url(text);
DROP FUNCTION platform_provider_execution.sha1_bytes(bytea);
