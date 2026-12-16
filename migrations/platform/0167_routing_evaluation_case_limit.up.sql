-- CR-ROUTING-EVAL-LIMIT-20261216: a routing evaluation may hold up to 1000 cases (was 50).
-- Only the case-count bounds change; every other part of each constraint is kept as it was.
DO $upgrade$
DECLARE definition text; changed text; hits integer;
BEGIN
    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conrelid = 'platform_agent.routing_evaluation_runs'::regclass
      AND conname = 'routing_evaluation_runs_check';
    changed := replace(definition, '<= 50)', '<= 1000)');
    hits := (length(definition) - length(replace(definition, '<= 50)', ''))) / length('<= 50)');
    IF hits <> 1 OR changed = definition THEN
        RAISE EXCEPTION 'routing_evaluation_runs_check case bound not found exactly once (%)', hits;
    END IF;
    EXECUTE 'ALTER TABLE platform_agent.routing_evaluation_runs DROP CONSTRAINT routing_evaluation_runs_check';
    EXECUTE 'ALTER TABLE platform_agent.routing_evaluation_runs ADD CONSTRAINT routing_evaluation_runs_check ' || changed;
END $upgrade$;

DO $bounds$
DECLARE entry text[]; target text; lowest integer;
BEGIN
    FOREACH entry SLICE 1 IN ARRAY ARRAY[
        ['routing_evaluation_results', '0'], ['routing_evaluation_outbox', '-1'],
        ['routing_evaluation_overrides', '0'], ['routing_evaluation_follow_ups', '0'],
        ['routing_evaluation_chat_turns', '0']] LOOP
        target := 'platform_agent.' || entry[1];
        lowest := entry[2]::integer;
        IF to_regclass(target) IS NOT NULL THEN
            EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', target, entry[1] || '_case_index_check');
            EXECUTE format('ALTER TABLE %s ADD CONSTRAINT %I CHECK (case_index BETWEEN %s AND 999)',
                target, entry[1] || '_case_index_check', lowest);
        END IF;
    END LOOP;
END $bounds$;
