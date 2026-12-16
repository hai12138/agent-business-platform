DO $downgrade$
DECLARE definition text; changed text; hits integer;
BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_runs WHERE jsonb_array_length(payload->'cases') > 50) THEN
        RAISE EXCEPTION 'retained routing evaluations with more than 50 cases' USING ERRCODE = '23514';
    END IF;
    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conrelid = 'platform_agent.routing_evaluation_runs'::regclass
      AND conname = 'routing_evaluation_runs_check';
    changed := replace(definition, '<= 1000)', '<= 50)');
    hits := (length(definition) - length(replace(definition, '<= 1000)', ''))) / length('<= 1000)');
    IF hits <> 1 OR changed = definition THEN
        RAISE EXCEPTION 'routing_evaluation_runs_check case bound not found exactly once (%)', hits;
    END IF;
    EXECUTE 'ALTER TABLE platform_agent.routing_evaluation_runs DROP CONSTRAINT routing_evaluation_runs_check';
    EXECUTE 'ALTER TABLE platform_agent.routing_evaluation_runs ADD CONSTRAINT routing_evaluation_runs_check ' || changed;
END $downgrade$;
DO $bounds_down$
DECLARE entry text[]; target text; lowest integer;
BEGIN
    FOREACH entry SLICE 1 IN ARRAY ARRAY[
        ['routing_evaluation_results', '0'], ['routing_evaluation_outbox', '-1'],
        ['routing_evaluation_overrides', '0'], ['routing_evaluation_follow_ups', '0'],
        ['routing_evaluation_chat_turns', '0']] LOOP
        target := 'platform_agent.' || entry[1];
        lowest := entry[2]::integer;
        IF to_regclass(target) IS NOT NULL THEN
            EXECUTE format('SELECT 1 FROM %s WHERE case_index > 49 LIMIT 1', target) INTO lowest;
            IF lowest IS NOT NULL THEN RAISE EXCEPTION 'retained case indexes above 49' USING ERRCODE = '23514'; END IF;
            lowest := entry[2]::integer;
            EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', target, entry[1] || '_case_index_check');
            EXECUTE format('ALTER TABLE %s ADD CONSTRAINT %I CHECK (case_index BETWEEN %s AND 49)',
                target, entry[1] || '_case_index_check', lowest);
        END IF;
    END LOOP;
END $bounds_down$;
