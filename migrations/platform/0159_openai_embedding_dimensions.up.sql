-- An Embedding admission may carry the model's declared vector size (`dimensions`) in its
-- openai-compatible options (every Bailian type now uses this protocol). Rewrites the live function.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$price-ARRAY['model_type','model','max_tokens','reasoning',$a$,
                                         $b$price-ARRAY['model_type','model','max_tokens','reasoning','dimensions',$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard options key list with reasoning not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
