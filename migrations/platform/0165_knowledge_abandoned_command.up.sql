-- A knowledge command whose run was stopped or given up on (终止 / unknown outcome). The engine lane is
-- released for later commands; the command itself, its dispatches and its accounting stay exactly as they
-- are (an unknown outcome is never rewritten), and its result is never published.
CREATE TABLE platform_content.abandoned_knowledge_command (
    command_id uuid PRIMARY KEY REFERENCES platform_knowledge_execution.command(id) ON DELETE RESTRICT,
    reason text NOT NULL CHECK (reason ~ '^[a-z][a-z0-9_]{0,99}$'),
    abandoned_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_abandoned_knowledge_command
    BEFORE UPDATE OR DELETE ON platform_content.abandoned_knowledge_command
    FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

-- The command guard refuses to finish a command that still has a dispatch without a known outcome
-- (an unknown provider answer must not be rewritten). A command the person has stopped or given up
-- on may be marked failed anyway: the dispatch facts stay as they are, and nothing is published.
DO $upgrade$
DECLARE source text; anchor text; replacement text;
BEGIN
    source := pg_get_functiondef('platform_knowledge_execution.command_guard()'::regprocedure);
    anchor := E'WHERE er.dispatch_id=d.id)\n    ) THEN RAISE EXCEPTION ''knowledge_unresolved_dispatch''';
    replacement := E'WHERE er.dispatch_id=d.id)\n'
        || E'        AND NOT EXISTS (SELECT 1 FROM platform_content.abandoned_knowledge_command ab\n'
        || E'          WHERE ab.command_id=NEW.id)\n'
        || E'    ) THEN RAISE EXCEPTION ''knowledge_unresolved_dispatch''';
    IF (length(source) - length(replace(source, anchor, ''))) <> length(anchor) THEN
        RAISE EXCEPTION 'command_guard anchor not found exactly once';
    END IF;
    EXECUTE replace(source, anchor, replacement);
END $upgrade$;
