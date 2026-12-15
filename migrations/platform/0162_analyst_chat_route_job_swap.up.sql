-- CR-ANALYST-CHAT-ROUTING-20261215: an analyst turn may swap its job once, from a finished routing call
-- (admission profile analyst-chat-route/1, claim completed) to the analysis job of the same context.
-- Everything else about the turn guard is unchanged. Rewrites the live function.
DO $migration$
DECLARE
    source text := pg_get_functiondef('platform_business.analyst_provider_turn_guard()'::regprocedure);
    first text := $b$    IF (OLD.status='generating' AND OLD.payload->>'execution_kind'='provider_execution'
        AND NEW.status IN ('questions','proposal') AND j=OLD.payload->'job') IS NOT TRUE THEN$b$;
    second text := $a$    IF OLD.status='generating' AND NEW.status='generating'
        AND OLD.payload->>'execution_kind'='provider_execution'
        AND (OLD.payload->'job'->>'id') IS DISTINCT FROM (j->>'id')
        AND (OLD.payload->'job'->>'context_hash')=(j->>'context_hash')
        AND EXISTS (SELECT FROM platform_provider_execution.admission o
            WHERE o.id=(OLD.payload->'job'->>'provider_admission_id')::uuid
            AND o.payload->'configuration'->>'execution_profile'='analyst-chat-route/1')
        AND EXISTS (SELECT FROM platform_provider_execution.completion f
            WHERE f.claim_id=(OLD.payload->'job'->>'id')::uuid)
        AND a.payload->'configuration'->>'execution_profile' IS DISTINCT FROM 'analyst-chat-route/1' THEN
        IF a.expires_at<=clock_timestamp() OR EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id) THEN
            RAISE EXCEPTION 'provider Analyst admission unavailable' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF (OLD.status='generating' AND OLD.payload->>'execution_kind'='provider_execution'
        AND NEW.status IN ('questions','proposal') AND j=OLD.payload->'job') IS NOT TRUE THEN$a$;
    hits integer := (length(source) - length(replace(source, first, ''))) / length(first);
BEGIN
    IF hits <> 1 THEN
        RAISE EXCEPTION 'analyst_provider_turn_guard differs (anchor hits: %)', hits;
    END IF;
    EXECUTE replace(source, first, second);
END
$migration$;
