-- platform_provider_execution.source_guard(): the generic wire seam may only record a receipt whose cost
-- equals the reserved cost (it must not release unverified savings). A hand patch on the reference
-- installation inverted that comparison (IS NOT DISTINCT FROM); this restores the rule. A fresh install
-- already has the correct text and is left unchanged; any other form of the line is refused.
DO $repair$
DECLARE source text; inverted text; correct text; hits integer;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    inverted := E'            ELSIF NEW.evidence_kind IS DISTINCT FROM ''synthetic_transport''\n'
        || E'                OR NEW.cost_minor_units IS NOT DISTINCT FROM c.reserved_minor_units THEN';
    correct := E'            ELSIF NEW.evidence_kind IS DISTINCT FROM ''synthetic_transport''\n'
        || E'                OR NEW.cost_minor_units IS DISTINCT FROM c.reserved_minor_units THEN';
    IF strpos(source, correct) > 0 AND strpos(source, inverted) = 0 THEN
        RETURN;
    END IF;
    hits := (length(source) - length(replace(source, inverted, ''))) / length(inverted);
    IF hits <> 1 THEN
        RAISE EXCEPTION 'provider guard generic seam rule not found in a known form';
    END IF;
    EXECUTE replace(source, inverted, correct);
END $repair$;
