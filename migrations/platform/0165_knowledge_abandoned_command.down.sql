DO $downgrade$
DECLARE source text; anchor text; replacement text;
BEGIN
    IF EXISTS (SELECT 1 FROM platform_content.abandoned_knowledge_command) THEN
        RAISE EXCEPTION 'retained abandoned knowledge commands' USING ERRCODE = '23514';
    END IF;
    source := pg_get_functiondef('platform_knowledge_execution.command_guard()'::regprocedure);
    replacement := E'WHERE er.dispatch_id=d.id)\n    ) THEN RAISE EXCEPTION ''knowledge_unresolved_dispatch''';
    anchor := E'WHERE er.dispatch_id=d.id)\n'
        || E'        AND NOT EXISTS (SELECT 1 FROM platform_content.abandoned_knowledge_command ab\n'
        || E'          WHERE ab.command_id=NEW.id)\n'
        || E'    ) THEN RAISE EXCEPTION ''knowledge_unresolved_dispatch''';
    IF (length(source) - length(replace(source, anchor, ''))) <> length(anchor) THEN
        RAISE EXCEPTION 'command_guard anchor not found exactly once';
    END IF;
    EXECUTE replace(source, anchor, replacement);
END $downgrade$;
DROP TABLE platform_content.abandoned_knowledge_command;
