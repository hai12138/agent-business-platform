-- A Vision model is approved and called like a Chat model (text in, text out): its admission carries
-- the Chat options. Relax only the registry-type equality of the openai-compatible admission guard.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$AND source.configuration->>'type'=price->>'model_type'$a$,
                                         $b$AND (source.configuration->>'type'=price->>'model_type' OR (source.configuration->>'type'='Vision' AND price->>'model_type'='Chat'))$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard registry type clause not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
