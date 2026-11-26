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
END $function$
