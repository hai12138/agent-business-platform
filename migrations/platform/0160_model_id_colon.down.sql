-- Model IDs of local servers contain ':' (Ollama: qwen3:8b, mimo-v2.6:9b, llama3.1:8b-instruct-q4_K_M).
-- Restore the stricter pattern in the model-name pattern of the openai-compatible admission guard. Rewrites the live function.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$price->>'model' ~ '^[A-Za-z0-9][A-Za-z0-9._:/-]*$'$a$,
                                         $b$price->>'model' ~ '^[A-Za-z0-9][A-Za-z0-9._/-]*$'$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard model name pattern with ':' not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
