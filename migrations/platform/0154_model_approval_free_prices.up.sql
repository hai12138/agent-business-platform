-- CR-MODEL-SIMPLIFY-PATCH A: a saved model is approved automatically; prices are optional metering (0 = tokens
-- only) and an approval does not expire. Existing approvals keep their own values and validity.
ALTER TABLE platform_provider_execution.model_approval
    DROP CONSTRAINT model_approval_input_minor_units_per_million_check,
    DROP CONSTRAINT model_approval_output_minor_units_per_million_check,
    DROP CONSTRAINT model_approval_check;
ALTER TABLE platform_provider_execution.model_approval
    ADD CONSTRAINT model_approval_input_minor_units_per_million_check
        CHECK (input_minor_units_per_million BETWEEN 0 AND 1000000000),
    ADD CONSTRAINT model_approval_output_minor_units_per_million_check
        CHECK (output_minor_units_per_million BETWEEN 0 AND 1000000000);
-- The admission guard validates the same prices inside the provider operator configuration.
DO $migration$
DECLARE
    definition text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    replaced text := replace(definition, '_minor_units_per_million'')::bigint BETWEEN 1 AND 1000000000',
                                         '_minor_units_per_million'')::bigint BETWEEN 0 AND 1000000000');
BEGIN
    IF replaced = definition THEN
        RAISE EXCEPTION 'source_guard price bounds not found';
    END IF;
    EXECUTE replaced;
END
$migration$;
