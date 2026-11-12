-- Disposable fixture only: offers sourced from sessions block this down.
DO $downgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.action_offer_source_guard()',
$b1$    IF NEW.source_kind='agent_session' THEN
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
            JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
            JOIN platform_conversation.session_tool_calls tool ON tool.turn_id=turn.id
            JOIN platform_conversation.session_runs run ON run.id=tool.run_id
            JOIN platform_conversation.session_run_endings ending ON ending.run_id=run.id
            WHERE head.id=NEW.conversation_id AND head.status='active' AND head.owner_id=NEW.owner_id
            AND head.revision=NEW.conversation_revision AND head.agent_version_id=NEW.agent_version_id
            AND head.agent_hash=NEW.agent_hash AND turn.id=NEW.turn_id AND turn.status='completed'
            AND turn.owner_id=NEW.owner_id AND turn.agent_version_id=NEW.agent_version_id
            AND tool.id=NEW.tool_call_id AND tool.conversation_id=NEW.conversation_id
            AND tool.owner_id=NEW.owner_id AND tool.kind='Action'
            AND tool.publication_id=NEW.publication_id
            AND tool.payload->'capability'=NEW.payload->'capability'
            AND ending.status='completed'
            AND tool.target_id IS NULL AND NEW.task_id IS NULL) THEN
            RAISE EXCEPTION 'conversation Action offer session source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$b1$,
$a1$    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$a1$),
    (2, 'platform_agent.task_action_offer_source_guard()',
$b2$    IF NEW.source_kind='agent_session' THEN
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
            JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
            JOIN platform_conversation.session_tool_calls tool ON tool.turn_id=turn.id
            JOIN platform_conversation.session_runs run ON run.id=tool.run_id
            JOIN platform_conversation.session_run_endings ending ON ending.run_id=run.id
            WHERE head.id=NEW.conversation_id AND head.status='active' AND head.owner_id=NEW.owner_id
            AND head.revision=NEW.conversation_revision AND head.agent_version_id=NEW.agent_version_id
            AND head.agent_hash=NEW.agent_hash AND turn.id=NEW.turn_id AND turn.status='completed'
            AND turn.owner_id=NEW.owner_id AND turn.agent_version_id=NEW.agent_version_id
            AND tool.id=NEW.tool_call_id AND tool.conversation_id=NEW.conversation_id
            AND tool.owner_id=NEW.owner_id AND tool.kind='Action'
            AND tool.publication_id=NEW.publication_id
            AND tool.payload->'capability'=NEW.payload->'capability'
            AND ending.status='completed'
            AND tool.target_id IS NOT DISTINCT FROM NEW.task_id AND NEW.task_id IS NOT NULL) THEN
            RAISE EXCEPTION 'conversation Task offer session source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$b2$,
$a2$    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$a2$)
    ) AS t(n, fn, after, before) ORDER BY n DESC LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        hits := (length(source) - length(replace(source, r.after, ''))) / length(r.after);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'agent session offer guard downgrade prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.after, r.before);
    END LOOP;
END $downgrade$;
DO $payload$
DECLARE definition text; tightened text; name text;
BEGIN
    SELECT conname, pg_get_constraintdef(oid) INTO name, definition FROM pg_constraint
        WHERE conrelid='platform_agent.action_offers'::regclass AND contype='c'
        AND pg_get_constraintdef(oid) LIKE '%IS DISTINCT FROM response_hash%';
    tightened := replace(replace(definition,
        '(NOT (((payload ->> ''response_id''::text))::uuid IS DISTINCT FROM response_id))',
        '(((payload ->> ''response_id''::text))::uuid = response_id)'),
        '(NOT ((payload ->> ''response_hash''::text) IS DISTINCT FROM response_hash))',
        '((payload ->> ''response_hash''::text) = response_hash)');
    EXECUTE format('ALTER TABLE platform_agent.action_offers DROP CONSTRAINT %I', name);
    EXECUTE format('ALTER TABLE platform_agent.action_offers ADD CONSTRAINT %I %s', name, tightened);
END $payload$;
ALTER TABLE platform_agent.action_offers DROP CONSTRAINT IF EXISTS action_offers_source_exactly_one;
ALTER TABLE platform_agent.action_offers ALTER COLUMN response_id SET NOT NULL;
ALTER TABLE platform_agent.action_offers ALTER COLUMN response_hash SET NOT NULL;
ALTER TABLE platform_agent.action_offers DROP COLUMN IF EXISTS tool_call_id;
ALTER TABLE platform_agent.action_offers DROP COLUMN IF EXISTS source_kind;
