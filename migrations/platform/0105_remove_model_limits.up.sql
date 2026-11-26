-- R4: no platform output/context cap or cost reservation on model calls; knowledge spend limits removed.
-- Surgical upgrades of the live guard functions (same technique as 0089); actual tokens and cost stay recorded.
DO $upgrade$
DECLARE source text; r record; hits integer;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    FOR r IN SELECT * FROM (VALUES
    (1, $x1$price ?& ARRAY['model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']
$x1$, $y1$price ?& ARRAY['model','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']
$y1$),
    (2, $x2$price ?& ARRAY['model_type','model','max_tokens','input_minor_units_per_million',$x2$, $y2$price ?& ARRAY['model_type','model','input_minor_units_per_million',$y2$),
    (3, $x3$AND jsonb_typeof(price->'max_tokens')='number' AND price->>'max_tokens' ~ '^[0-9]+$'
                AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216$x3$, $y3$AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb OR (jsonb_typeof(price->'max_tokens')='number'
                    AND price->>'max_tokens' ~ '^[0-9]+$' AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216))$y3$),
    (4, $x4$AND jsonb_typeof(price->'max_tokens')='number' AND price->>'max_tokens' ~ '^[0-9]+$'
                        AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216$x4$, $y4$AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb OR (jsonb_typeof(price->'max_tokens')='number'
                            AND price->>'max_tokens' ~ '^[0-9]+$' AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216))$y4$),
    (5, $x5$        IF a.id IS NULL OR NEW.completed_at<c.created_at
            OR NEW.cost_minor_units>c.reserved_minor_units THEN$x5$, $y5$        IF a.id IS NULL OR NEW.completed_at<c.created_at
            OR NEW.cost_minor_units<0 THEN$y5$),
    (6, $x6$AND NEW.input_tokens<=1048576
                    AND NEW.output_tokens<=(price->>'max_tokens')::bigint) IS NOT TRUE THEN$x6$, $y6$AND NEW.input_tokens>=0
                    AND NEW.output_tokens>=0) IS NOT TRUE THEN$y6$),
    (7, $x7$AND NEW.input_tokens<=1048576
                        AND NEW.output_tokens<=(price->>'max_tokens')::bigint) IS NOT TRUE THEN$x7$, $y7$AND NEW.input_tokens>=0
                        AND NEW.output_tokens>=0) IS NOT TRUE THEN$y7$),
    (8, $x8$    IF attempts>=a.attempt_limit OR spent+NEW.reserved_minor_units>a.total_minor_units THEN$x8$, $y8$    IF attempts>=a.attempt_limit THEN$y8$)
    ) AS t(n, before, after) ORDER BY n LOOP
        IF strpos(source, r.after) > 0 AND strpos(source, r.before) = 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'provider source guard prerequisite differs: %', r.n;
        END IF;
        source := replace(source, r.before, r.after);
    END LOOP;
    EXECUTE source;
END $upgrade$;

CREATE OR REPLACE FUNCTION platform_knowledge_execution.dispatch_guard() RETURNS trigger LANGUAGE plpgsql AS $function$
DECLARE c platform_knowledge_execution.command;
BEGIN
  SELECT * INTO STRICT c FROM platform_knowledge_execution.command WHERE id=NEW.command_id FOR UPDATE;
  IF c.status NOT IN ('running','waiting_engine') THEN RAISE EXCEPTION 'knowledge_workload_inactive'; END IF;
  RETURN NEW;
END $function$;
