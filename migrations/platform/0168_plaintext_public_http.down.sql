-- Removes `allow_plaintext_public_http` from the allowed openai-compatible admission option keys again.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$price-ARRAY['model_type','model','max_tokens','reasoning','dimensions','allow_plaintext_public_http',$a$,
                                         $b$price-ARRAY['model_type','model','max_tokens','reasoning','dimensions',$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard allow_plaintext_public_http key not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
