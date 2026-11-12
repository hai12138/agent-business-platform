-- CR-PLATFORM-SIMPLIFY-001 D1: DSH-hosted agent session runs. Insert-only platform records; a session run is the
-- durable claim of a session turn, so routing-claim turns keep exactly their previous rules.
CREATE TABLE IF NOT EXISTS platform_conversation.session_runs (
    id uuid PRIMARY KEY,
    turn_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    turn_revision bigint NOT NULL CHECK (turn_revision=2),
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    configuration_id uuid NOT NULL,
    configuration_revision bigint NOT NULL CHECK (configuration_revision>0),
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    model_evidence_hash text NOT NULL CHECK (model_evidence_hash ~ '^[a-f0-9]{64}$'),
    tools_hash text NOT NULL CHECK (tools_hash ~ '^[a-f0-9]{64}$'),
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (id,turn_id,conversation_id,owner_id),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'conversation_id')::uuid=conversation_id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
        AND payload->>'tools_hash'=tools_hash AND payload->>'integrity_hash'=integrity_hash
        AND (payload->>'created_at')::timestamptz=created_at) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_conversation.session_run_endings (
    run_id uuid PRIMARY KEY REFERENCES platform_conversation.session_runs(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('completed','cancelled','failed')),
    error_code text CHECK (char_length(error_code) BETWEEN 1 AND 120),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    CHECK ((status='failed')=(error_code IS NOT NULL) OR status='cancelled'),
    CHECK (((payload->>'run_id')::uuid=run_id AND payload->>'status'=status
        AND payload->>'error_code' IS NOT DISTINCT FROM error_code
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_conversation.session_steps (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES platform_conversation.session_runs(id) ON DELETE RESTRICT,
    step_index integer NOT NULL CHECK (step_index>=1),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (run_id,step_index),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND (payload->>'step_index')::integer=step_index AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_conversation.session_tool_calls (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES platform_conversation.session_runs(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    call_index integer NOT NULL CHECK (call_index>=1),
    seq integer NOT NULL CHECK (seq>=1),
    dsh_call_id text NOT NULL CHECK (char_length(dsh_call_id) BETWEEN 1 AND 200),
    tool_name text NOT NULL CHECK (char_length(tool_name) BETWEEN 1 AND 128),
    publication_id uuid NOT NULL REFERENCES platform_publication.publications(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind IN ('Query','Action')),
    target_id uuid,
    input jsonb NOT NULL CHECK (pg_column_size(input)<=65536),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (run_id,call_index),
    UNIQUE (run_id,seq),
    UNIQUE (id,run_id,turn_id,conversation_id,owner_id),
    FOREIGN KEY (run_id,turn_id,conversation_id,owner_id)
        REFERENCES platform_conversation.session_runs(id,turn_id,conversation_id,owner_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'run_id')::uuid=run_id
        AND (payload->'capability'->>'publication_id')::uuid=publication_id
        AND payload->>'kind'=kind AND payload->>'tool_name'=tool_name
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_conversation.session_tool_results (
    tool_call_id uuid PRIMARY KEY REFERENCES platform_conversation.session_tool_calls(id) ON DELETE RESTRICT,
    status text NOT NULL CHECK (status IN ('ok','error','denied')),
    result jsonb CHECK (result IS NULL OR pg_column_size(result)<=65536),
    invocation_id uuid,
    offer_id uuid,
    error_code text CHECK (char_length(error_code) BETWEEN 1 AND 120),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    CHECK ((status='ok')=(error_code IS NULL)),
    CHECK (invocation_id IS NULL OR offer_id IS NULL)
);
CREATE TABLE IF NOT EXISTS platform_conversation.session_messages (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES platform_conversation.session_runs(id) ON DELETE RESTRICT,
    step_index integer NOT NULL CHECK (step_index>=1),
    seq integer NOT NULL CHECK (seq>=1),
    text text NOT NULL CHECK (char_length(text) BETWEEN 1 AND 16000 AND text ~ '[^[:space:]]'),
    text_trust text NOT NULL CHECK (text_trust='untrusted'),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    UNIQUE (run_id,step_index),
    UNIQUE (run_id,seq)
);

CREATE OR REPLACE FUNCTION platform_conversation.session_run_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turns turn
        JOIN platform_agent.versions agent ON agent.id=turn.agent_version_id
        WHERE turn.id=NEW.turn_id AND turn.status='routing' AND turn.revision=NEW.turn_revision
        AND turn.conversation_id=NEW.conversation_id AND turn.owner_id=NEW.owner_id
        AND turn.agent_version_id=NEW.agent_version_id AND turn.agent_hash=NEW.agent_hash
        AND agent.hash=NEW.agent_hash AND turn.payload->>'trace_id'=NEW.payload->>'trace_id'
        AND turn.updated_at=NEW.created_at) THEN
        RAISE EXCEPTION 'session run source mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT 1 FROM platform_conversation.routing_claims WHERE turn_id=NEW.turn_id) THEN
        RAISE EXCEPTION 'turn already has a routing claim' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.session_run_ending_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.session_runs run
        JOIN platform_conversation.turns turn ON turn.id=run.turn_id
        WHERE run.id=NEW.run_id AND turn.status=NEW.status AND turn.updated_at=NEW.created_at) THEN
        RAISE EXCEPTION 'session run ending source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.session_step_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous integer;
BEGIN
    IF EXISTS (SELECT 1 FROM platform_conversation.session_run_endings WHERE run_id=NEW.run_id) THEN
        RAISE EXCEPTION 'session run already ended' USING ERRCODE='23514';
    END IF;
    SELECT COALESCE(max(step_index),0) INTO previous FROM platform_conversation.session_steps WHERE run_id=NEW.run_id;
    IF NEW.step_index<>previous+1 THEN
        RAISE EXCEPTION 'session step index must be monotonic' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.session_next_seq(run uuid) RETURNS integer
LANGUAGE sql STABLE AS $$
    SELECT COALESCE(GREATEST(
        (SELECT max(seq) FROM platform_conversation.session_messages WHERE run_id=run),
        (SELECT max(seq) FROM platform_conversation.session_tool_calls WHERE run_id=run)),0)+1
$$;
CREATE OR REPLACE FUNCTION platform_conversation.session_tool_call_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.seq<>platform_conversation.session_next_seq(NEW.run_id)
        OR EXISTS (SELECT 1 FROM platform_conversation.session_run_endings WHERE run_id=NEW.run_id)
        OR NOT EXISTS (SELECT 1 FROM platform_conversation.session_runs run
            JOIN platform_agent.version_capabilities selected ON selected.version_id=run.agent_version_id
            WHERE run.id=NEW.run_id AND selected.publication_id=NEW.publication_id
            AND selected.payload=NEW.payload->'capability') THEN
        RAISE EXCEPTION 'session tool call source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.session_tool_result_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.invocation_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM platform_agent.invocations invocation
        WHERE invocation.id=NEW.invocation_id AND invocation.tool_call_id=NEW.tool_call_id) THEN
        RAISE EXCEPTION 'session tool result invocation mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.session_message_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.seq<>platform_conversation.session_next_seq(NEW.run_id)
        OR EXISTS (SELECT 1 FROM platform_conversation.session_run_endings WHERE run_id=NEW.run_id)
        OR NOT EXISTS (SELECT 1 FROM platform_conversation.session_steps
            WHERE run_id=NEW.run_id AND step_index=NEW.step_index) THEN
        RAISE EXCEPTION 'session message source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DO $triggers$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['session_runs','session_run_endings','session_steps','session_tool_calls','session_tool_results','session_messages'] LOOP
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE UPDATE OR DELETE ON platform_conversation.%I FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change()', t||'_change', t);
        EXECUTE format('CREATE OR REPLACE TRIGGER %I BEFORE TRUNCATE ON platform_conversation.%I FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change()', t||'_truncate', t);
    END LOOP;
END $triggers$;
CREATE OR REPLACE TRIGGER session_run_source BEFORE INSERT ON platform_conversation.session_runs
FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_run_guard();
CREATE OR REPLACE TRIGGER session_run_ending_source BEFORE INSERT ON platform_conversation.session_run_endings
FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_run_ending_guard();
CREATE OR REPLACE TRIGGER session_step_source BEFORE INSERT ON platform_conversation.session_steps
FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_step_guard();
CREATE OR REPLACE TRIGGER session_tool_call_source BEFORE INSERT ON platform_conversation.session_tool_calls
FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_tool_call_guard();
CREATE OR REPLACE TRIGGER session_tool_result_source BEFORE INSERT ON platform_conversation.session_tool_results
FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_tool_result_guard();
CREATE OR REPLACE TRIGGER session_message_source BEFORE INSERT ON platform_conversation.session_messages
FOR EACH ROW EXECUTE FUNCTION platform_conversation.session_message_guard();

-- Turn completion: a session run is the durable claim of its turn; completed needs an ending, not a response.
CREATE OR REPLACE FUNCTION platform_conversation.routing_turn_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE claimed boolean; session boolean;
BEGIN
    claimed := EXISTS (SELECT 1 FROM platform_conversation.routing_claims WHERE turn_id=NEW.id);
    session := EXISTS (SELECT 1 FROM platform_conversation.session_runs WHERE turn_id=NEW.id);
    IF claimed AND session THEN
        RAISE EXCEPTION 'turn cannot have a routing claim and a session run' USING ERRCODE='23514';
    END IF;
    IF NEW.status IN ('routing','completed','failed')
        OR (TG_OP='UPDATE' AND OLD.status='routing' AND NEW.status='cancelled') THEN
        IF NOT claimed AND NOT session THEN
            RAISE EXCEPTION 'durable routing claim required' USING ERRCODE='23514';
        END IF;
    END IF;
    IF NEW.status='completed' AND session AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.session_run_endings e
        JOIN platform_conversation.session_runs r ON r.id=e.run_id
        WHERE r.turn_id=NEW.id AND e.status='completed'
    ) THEN
        RAISE EXCEPTION 'completed session run ending required' USING ERRCODE='23514';
    END IF;
    IF NEW.status='completed' AND claimed AND NOT EXISTS (
        SELECT 1 FROM platform_conversation.assistant_responses
        WHERE turn_id=NEW.id AND turn_revision=NEW.revision
    ) THEN
        RAISE EXCEPTION 'completed routing response required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;

-- Invocations: exactly one source, a routing response or a session tool call.
ALTER TABLE platform_agent.invocations
    ADD COLUMN IF NOT EXISTS source_kind text NOT NULL DEFAULT 'routing' CHECK (source_kind IN ('routing','agent_session')),
    ADD COLUMN IF NOT EXISTS tool_call_id uuid UNIQUE REFERENCES platform_conversation.session_tool_calls(id) ON DELETE RESTRICT;
ALTER TABLE platform_agent.invocations ALTER COLUMN response_id DROP NOT NULL;
ALTER TABLE platform_agent.invocations ALTER COLUMN response_hash DROP NOT NULL;
ALTER TABLE platform_agent.invocations ADD CONSTRAINT invocations_source_exactly_one CHECK (
    (source_kind='routing' AND response_id IS NOT NULL AND response_hash IS NOT NULL AND tool_call_id IS NULL)
    OR (source_kind='agent_session' AND tool_call_id IS NOT NULL AND response_id IS NULL AND response_hash IS NULL));
ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS invocations_check;
ALTER TABLE platform_agent.invocations ADD CONSTRAINT invocations_check
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'response_id')::uuid IS NOT DISTINCT FROM response_id
        AND payload->>'response_hash' IS NOT DISTINCT FROM response_hash
        AND (payload->>'tool_call_id')::uuid IS NOT DISTINCT FROM tool_call_id
        AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
        AND (payload->'capability'->>'publication_id')::uuid=publication_id
        AND (payload->'capability'->>'candidate_id')::uuid=candidate_id
        AND payload->'capability'->>'digest'=digest
        AND (payload->'capability'->>'business_id')::uuid=business_id
        AND (payload->'capability'->>'business_version_id')::uuid=business_version_id
        AND payload->'capability'->>'business_hash'=business_hash
        AND (payload->'capability'->>'capability_id')::uuid=capability_id
        AND payload->'capability'->>'capability_version'=capability_version
        AND payload->>'mode'=mode AND payload->'request'->>'idempotency_key'=key
        AND (payload->'request'->>'publication_id')::uuid=publication_id
        AND payload->>'request_hash'=request_hash AND (payload->>'execution_id')::uuid=execution_id
        AND (payload->>'request_id')::uuid=request_id AND (payload->>'trace_id')::uuid=trace_id
        AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'integrity_hash'=integrity_hash) IS TRUE);

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.invocation_source_guard()',
$b1$    IF NOT EXISTS (SELECT 1 FROM platform_conversation.assistant_responses response
        JOIN platform_conversation.turns turn ON turn.id=response.turn_id$b1$,
$a1$    IF NEW.source_kind='agent_session' THEN
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.session_tool_calls tool
            JOIN platform_conversation.session_runs run ON run.id=tool.run_id
            JOIN platform_conversation.turns turn ON turn.id=run.turn_id
            JOIN platform_agent.versions version ON version.id=turn.agent_version_id
            WHERE tool.id=NEW.tool_call_id AND tool.turn_id=NEW.turn_id
            AND tool.conversation_id=NEW.conversation_id AND tool.owner_id=NEW.owner_id
            AND turn.status='routing' AND turn.agent_version_id=NEW.agent_version_id
            AND turn.agent_hash=NEW.agent_hash AND version.hash=NEW.agent_hash
            AND tool.kind='Query' AND tool.publication_id=NEW.publication_id
            AND tool.payload->'capability'=NEW.payload->'capability') THEN
            RAISE EXCEPTION 'invocation session source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_conversation.assistant_responses response
        JOIN platform_conversation.turns turn ON turn.id=response.turn_id$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$        agent := configuration->>'execution_profile' IS NOT DISTINCT FROM 'agent-intent-classification/1';$b2$,
$a2$        agent := COALESCE(configuration->>'execution_profile','') IN ('agent-intent-classification/1','agent-session/1');$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$            OR configuration->>'allowed_context' IS DISTINCT FROM 'agent-context/1') THEN$b3$,
$a3$            OR configuration->>'allowed_context' IS DISTINCT FROM CASE WHEN configuration->>'execution_profile'='agent-session/1'
                THEN 'agent-session-context/1' ELSE 'agent-context/1' END) THEN$a3$),
    (4, 'platform_provider_execution.source_guard()',
$b4$    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$b4$,
$a4$    IF (NEW.source='agent_session_step') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'agent-session/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT FROM platform_provider_execution.revocation WHERE admission_id=a.id)$a4$),
    (5, 'platform_provider_execution.source_guard()',
$b5$(NEW.source='agent_intent' AND EXISTS ($b5$,
$a5$(NEW.source IN ('agent_intent','agent_session_step') AND EXISTS ($a5$),
    (6, 'platform_provider_execution.source_guard()',
$b6$    ELSIF NEW.source='agent_intent' THEN$b6$,
$a6$    ELSIF NEW.source='agent_session_step' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_conversation.session_steps s
            JOIN platform_conversation.session_runs r ON r.id=s.run_id
            JOIN platform_conversation.turns t ON t.id=r.turn_id AND t.revision=r.turn_revision
            JOIN platform_agent.versions v ON v.id=r.agent_version_id
            WHERE s.id=NEW.source_id AND t.status='routing' AND r.owner_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_conversation.session_run_endings x WHERE x.run_id=r.id)
            AND v.payload->'configuration'->'model_policy'=jsonb_build_object(
                'resource_id',a.policy_id::text,'version',a.policy_revision::text)) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='agent_intent' THEN$a6$),
    (7, 'platform_provider_execution.source_guard()',
$b7$configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1','failure-diagnosis-context/1')$b7$,
$a7$configuration->>'allowed_context' IN ('agent-context/1','analyst-context/1','routing-case-context/1','instruction-repair-context/1','failure-diagnosis-context/1','agent-session-context/1')$a7$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        -- Row 5 exists only where the exact-policy proposal (retained policy revisions) is installed.
        IF r.n = 5 AND strpos(source, r.before) = 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'agent session guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check
    CHECK (source IN ('connection_test','analyst_job','agent_intent','routing_case_generation','agent_instruction_repair','routing_failure_diagnosis','agent_session_step'));
