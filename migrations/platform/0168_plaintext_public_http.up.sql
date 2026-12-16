-- CR-MODEL-PUBLIC-HTTP-20261216: an openai-compatible admission may carry
-- `allow_plaintext_public_http` (the owner accepted a public plain-http address). Rewrites the live function.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, $a$price-ARRAY['model_type','model','max_tokens','reasoning','dimensions',$a$,
                                         $b$price-ARRAY['model_type','model','max_tokens','reasoning','dimensions','allow_plaintext_public_http',$b$);
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard options key list with dimensions not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
