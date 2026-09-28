-- Never erase/undo an executed Conversation effect or expose it to an older unguarded worker.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_runtime.instances WHERE source='conversation') THEN
        RAISE EXCEPTION 'retain Conversation start facts' USING ERRCODE='P1004';
    END IF;
    IF to_regclass('platform_agent.action_executions') IS NOT NULL
        AND EXISTS (SELECT 1 FROM platform_agent.action_executions) THEN
        RAISE EXCEPTION 'retain Conversation execution associations' USING ERRCODE='P1004';
    END IF;
END; $$;
DROP TRIGGER IF EXISTS conversation_start_association ON platform_runtime.instances;
DROP TABLE IF EXISTS platform_agent.action_execution_outbox RESTRICT;
DROP TABLE IF EXISTS platform_agent.action_executions RESTRICT;
DROP FUNCTION IF EXISTS platform_agent.action_execution_event_guard() RESTRICT;
DROP FUNCTION IF EXISTS platform_agent.action_execution_source_guard() RESTRICT;
DROP FUNCTION IF EXISTS platform_runtime.conversation_start_guard() RESTRICT;
DO $$
DECLARE names text[]; expressions text[]; normalized text;
BEGIN
    SELECT array_agg(c.conname::text), array_agg(pg_get_expr(c.conbin,c.conrelid))
        INTO names,expressions
        FROM pg_constraint c
        WHERE c.conrelid='platform_runtime.instances'::regclass AND c.contype='c'
        AND c.conkey=ARRAY[(SELECT attnum FROM pg_attribute
            WHERE attrelid=c.conrelid AND attname='source' AND NOT attisdropped)];
    normalized := regexp_replace(replace(expressions[1],'::text',''),'[[:space:]()]','','g');
    IF cardinality(names) IS DISTINCT FROM 1 OR normalized NOT IN (
        'source=ANYARRAY[''api'',''admin_test'']',
        'source=ANYARRAY[''api'',''admin_test'',''conversation'']') THEN
        RAISE EXCEPTION 'unexpected Runtime source constraint' USING ERRCODE='23514';
    END IF;
    EXECUTE format('ALTER TABLE platform_runtime.instances DROP CONSTRAINT %I',names[1]);
    ALTER TABLE platform_runtime.instances ADD CONSTRAINT instances_source_check
        CHECK (source IN ('api','admin_test'));
END; $$;
