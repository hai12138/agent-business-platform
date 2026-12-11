DO $migration$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_provider_execution.model_approval
               WHERE input_minor_units_per_million = 0 OR output_minor_units_per_million = 0
                  OR valid_until > approved_at + interval '365 days') THEN
        RAISE EXCEPTION 'free or unexpiring model approvals exist';
    END IF;
    IF EXISTS (SELECT 1 FROM platform_provider_execution.admission
               WHERE payload->'configuration' @> '{"openai_compatible": {"input_minor_units_per_million": 0}}'
                  OR payload->'configuration' @> '{"deepseek": {"input_minor_units_per_million": 0}}') THEN
        RAISE EXCEPTION 'free provider admissions exist';
    END IF;
END
$migration$;
ALTER TABLE platform_provider_execution.model_approval
    DROP CONSTRAINT model_approval_input_minor_units_per_million_check,
    DROP CONSTRAINT model_approval_output_minor_units_per_million_check;
ALTER TABLE platform_provider_execution.model_approval
    ADD CONSTRAINT model_approval_input_minor_units_per_million_check
        CHECK (input_minor_units_per_million BETWEEN 1 AND 1000000000),
    ADD CONSTRAINT model_approval_output_minor_units_per_million_check
        CHECK (output_minor_units_per_million BETWEEN 1 AND 1000000000),
    ADD CONSTRAINT model_approval_check CHECK (valid_until <= approved_at + interval '365 days');
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, '_minor_units_per_million'')::bigint BETWEEN 0 AND 1000000000',
                                         '_minor_units_per_million'')::bigint BETWEEN 1 AND 1000000000');
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard price bounds not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
