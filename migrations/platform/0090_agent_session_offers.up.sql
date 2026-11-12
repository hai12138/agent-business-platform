-- CR-PLATFORM-SIMPLIFY-001 D2: conversation Action offers sourced from a stored agent-session tool call.
-- Confirmation guards compare only the stored offer, so they need no session branch.
ALTER TABLE platform_agent.action_offers
    ADD COLUMN IF NOT EXISTS source_kind text NOT NULL DEFAULT 'routing' CHECK (source_kind IN ('routing','agent_session')),
    ADD COLUMN IF NOT EXISTS tool_call_id uuid UNIQUE REFERENCES platform_conversation.session_tool_calls(id) ON DELETE RESTRICT;
ALTER TABLE platform_agent.action_offers ALTER COLUMN response_id DROP NOT NULL;
ALTER TABLE platform_agent.action_offers ALTER COLUMN response_hash DROP NOT NULL;
ALTER TABLE platform_agent.action_offers ADD CONSTRAINT action_offers_source_exactly_one CHECK (
    (source_kind='routing' AND response_id IS NOT NULL AND response_hash IS NOT NULL AND tool_call_id IS NULL)
    OR (source_kind='agent_session' AND tool_call_id IS NOT NULL AND response_id IS NULL AND response_hash IS NULL));

DO $payload$
DECLARE definition text; relaxed text; name text;
BEGIN
    SELECT conname, pg_get_constraintdef(oid) INTO name, definition FROM pg_constraint
        WHERE conrelid='platform_agent.action_offers'::regclass AND contype='c'
        AND pg_get_constraintdef(oid) LIKE '%payload ->> ''response_hash''::text) = response_hash%';
    relaxed := replace(replace(definition,
        '(((payload ->> ''response_id''::text))::uuid = response_id)',
        '(((payload ->> ''response_id''::text))::uuid IS NOT DISTINCT FROM response_id)'),
        '((payload ->> ''response_hash''::text) = response_hash)',
        '((payload ->> ''response_hash''::text) IS NOT DISTINCT FROM response_hash)');
    IF definition IS NULL OR relaxed = definition
        OR relaxed NOT LIKE '%IS NOT DISTINCT FROM response_id%'
        OR relaxed NOT LIKE '%IS NOT DISTINCT FROM response_hash%' THEN
        RAISE EXCEPTION 'action offer payload contract differs';
    END IF;
    EXECUTE format('ALTER TABLE platform_agent.action_offers DROP CONSTRAINT %I', name);
    EXECUTE format('ALTER TABLE platform_agent.action_offers ADD CONSTRAINT %I %s', name, relaxed);
END $payload$;

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.action_offer_source_guard()',
$b1$    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$b1$,
$a1$    IF NEW.source_kind='agent_session' THEN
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
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$a1$),
    (2, 'platform_agent.task_action_offer_source_guard()',
$b2$    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$b2$,
$a2$    IF NEW.source_kind='agent_session' THEN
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
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id$a2$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'agent session offer guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
