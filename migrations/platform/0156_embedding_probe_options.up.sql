-- openai-compatible Embedding/Reranker probes omit `max_tokens` from the serialized options (exclude-if-none), which
-- the admission guard rejected; accept an absent key as well as an explicit null. Rewrites the live function.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$AND price->'max_tokens'='null'::jsonb$a$,
                                         $b$AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb)$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard max_tokens clause not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
