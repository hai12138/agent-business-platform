-- Chat admissions may carry the model's `reasoning` mode (the business analyst's highest reasoning setting).
-- Allow the key in the openai-compatible options of the admission guard. Rewrites the live function.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$price-ARRAY['model_type','model','max_tokens',$a$,
                                         $b$price-ARRAY['model_type','model','max_tokens','reasoning',$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard options key list not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
