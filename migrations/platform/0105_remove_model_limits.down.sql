DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_provider_execution.admission
               WHERE payload->'configuration'->'deepseek' IS NOT NULL
                 AND payload->'configuration'->'deepseek'<>'null'::jsonb
                 AND NOT (payload->'configuration'->'deepseek' ? 'max_tokens'))
       OR EXISTS (SELECT 1 FROM platform_provider_execution.admission
               WHERE payload->'configuration'->'openai_compatible' IS NOT NULL
                 AND payload->'configuration'->'openai_compatible'<>'null'::jsonb
                 AND payload->'configuration'->'openai_compatible'->>'model_type'='Chat'
                 AND NOT (payload->'configuration'->'openai_compatible' ? 'max_tokens')) THEN
        RAISE EXCEPTION 'retain uncapped model admissions' USING ERRCODE='P1004';
    END IF;
END; $$;
DO $upgrade$
DECLARE source text; r record; hits integer;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    FOR r IN SELECT * FROM (VALUES
    (1, $x1$price ?& ARRAY['model','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']
$x1$, $y1$price ?& ARRAY['model','max_tokens','input_minor_units_per_million',
                    'output_minor_units_per_million','price_reference','price_valid_until']
$y1$),
    (2, $x2$price ?& ARRAY['model_type','model','input_minor_units_per_million',$x2$, $y2$price ?& ARRAY['model_type','model','max_tokens','input_minor_units_per_million',$y2$),
    (3, $x3$AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb OR (jsonb_typeof(price->'max_tokens')='number'
                    AND price->>'max_tokens' ~ '^[0-9]+$' AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216))$x3$, $y3$AND jsonb_typeof(price->'max_tokens')='number' AND price->>'max_tokens' ~ '^[0-9]+$'
                AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216$y3$),
    (4, $x4$AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb OR (jsonb_typeof(price->'max_tokens')='number'
                            AND price->>'max_tokens' ~ '^[0-9]+$' AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216))$x4$, $y4$AND jsonb_typeof(price->'max_tokens')='number' AND price->>'max_tokens' ~ '^[0-9]+$'
                        AND (price->>'max_tokens')::bigint BETWEEN 1 AND 393216$y4$),
    (5, $x5$        IF a.id IS NULL OR NEW.completed_at<c.created_at
            OR NEW.cost_minor_units<0 THEN$x5$, $y5$        IF a.id IS NULL OR NEW.completed_at<c.created_at
            OR NEW.cost_minor_units>c.reserved_minor_units THEN$y5$),
    (6, $x6$AND NEW.input_tokens>=0
                    AND NEW.output_tokens>=0) IS NOT TRUE THEN$x6$, $y6$AND NEW.input_tokens<=1048576
                    AND NEW.output_tokens<=(price->>'max_tokens')::bigint) IS NOT TRUE THEN$y6$),
    (7, $x7$AND NEW.input_tokens>=0
                        AND NEW.output_tokens>=0) IS NOT TRUE THEN$x7$, $y7$AND NEW.input_tokens<=1048576
                        AND NEW.output_tokens<=(price->>'max_tokens')::bigint) IS NOT TRUE THEN$y7$),
    (8, $x8$    IF attempts>=a.attempt_limit THEN$x8$, $y8$    IF attempts>=a.attempt_limit OR spent+NEW.reserved_minor_units>a.total_minor_units THEN$y8$)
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

CREATE OR REPLACE FUNCTION platform_knowledge_execution.dispatch_guard()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
DECLARE c platform_knowledge_execution.command; b jsonb; u record; p jsonb:=NEW.payload;
BEGIN
  SELECT * INTO STRICT c FROM platform_knowledge_execution.command WHERE id=NEW.command_id FOR UPDATE;
  IF c.status NOT IN ('running','waiting_engine') THEN RAISE EXCEPTION 'knowledge_workload_inactive'; END IF;
  IF NEW.kind='engine' THEN RETURN NEW; END IF;
  SELECT payload INTO STRICT b FROM platform_knowledge_execution.budget WHERE id=c.budget_id FOR UPDATE;
  SELECT count(*) AS requests, coalesce(sum((d.payload->>'input_bytes')::bigint),0) AS bytes,
    coalesce(sum(coalesce((r.payload->>'actual_tokens')::numeric,
      CASE WHEN r.payload->>'disposition'='cancelled' THEN 0 ELSE (d.payload->>'max_tokens')::numeric END)),0) AS tokens,
    coalesce(sum(coalesce((r.payload->>'actual_cost_minor')::numeric,
      CASE WHEN r.payload->>'disposition'='cancelled' THEN 0 ELSE (d.payload->>'max_cost_minor')::numeric END)),0) AS cost
  INTO u FROM platform_knowledge_execution.dispatch d
  JOIN platform_knowledge_execution.command dc ON dc.id=d.command_id
  LEFT JOIN platform_knowledge_execution.result r ON r.dispatch_id=d.id
  WHERE dc.budget_id=c.budget_id AND d.kind='embedding';
  IF clock_timestamp()>=(b->>'expires_at')::timestamptz
    OR (p->>'max_tokens')::numeric>(b->'limit'->>'request_max_tokens')::numeric
    OR (p->>'max_cost_minor')::numeric<>ceil((p->>'max_tokens')::numeric
      *(b->'model'->>'rate_numerator')::numeric/(b->'model'->>'rate_denominator')::numeric)
    OR u.requests+1>(b->'limit'->>'max_requests')::numeric
    OR u.bytes+(p->>'input_bytes')::numeric>(b->'limit'->>'max_input_bytes')::numeric
    OR u.tokens+(p->>'max_tokens')::numeric>(b->'limit'->>'max_tokens')::numeric
    OR u.cost+(p->>'max_cost_minor')::numeric>(b->'limit'->>'max_cost_minor')::numeric
  THEN RAISE EXCEPTION 'knowledge_budget_exhausted'; END IF;
  RETURN NEW;
END $function$;
