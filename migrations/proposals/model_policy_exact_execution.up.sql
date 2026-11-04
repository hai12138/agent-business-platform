-- L03: retained Agent policy revisions, with current disable/credential/model checks intact.
-- A surgical function upgrade preserves locally installed provider protocol extensions.
-- No row/table is created, rewritten or removed. Caller owns backup and transaction.
DO $upgrade$
DECLARE source text; before_admission text; after_admission text;
    before_claim text; after_claim text;
BEGIN
    source := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    before_admission := $old$SELECT v.configuration,p.revision,p.disabled,p.environment INTO source
            FROM platform_provider_execution.current_policy p
            JOIN platform_provider_execution.policy_revision v
            ON v.aggregate_id=p.id AND v.revision=p.revision WHERE p.id=NEW.policy_id;$old$;
    after_admission := $new$SELECT v.configuration,v.revision,p.disabled,p.environment INTO source
            FROM platform_provider_execution.current_policy p
            JOIN platform_provider_execution.policy_revision v
            ON v.aggregate_id=p.id AND v.revision=CASE WHEN agent THEN NEW.policy_revision
                ELSE p.revision END WHERE p.id=NEW.policy_id; -- l03-exact-agent-policy$new$;
    before_claim := 'AND p.revision=a.policy_revision AND NOT p.disabled) THEN';
    after_claim := $new$AND NOT p.disabled AND (p.revision=a.policy_revision OR
                (NEW.source='agent_intent' AND EXISTS (
                    SELECT FROM platform_provider_execution.policy_revision retained
                    WHERE retained.aggregate_id=p.id AND retained.revision=a.policy_revision)))) THEN$new$;
    IF strpos(source,after_admission)>0 AND strpos(source,after_claim)>0 THEN RETURN; END IF;
    IF (length(source)-length(replace(source,before_admission,'')))<>length(before_admission)
        OR (length(source)-length(replace(source,before_claim,'')))<>length(before_claim) THEN
        RAISE EXCEPTION 'model policy source guard prerequisite differs';
    END IF;
    EXECUTE replace(replace(source,before_admission,after_admission),before_claim,after_claim);
END $upgrade$;
