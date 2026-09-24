CREATE TABLE IF NOT EXISTS platform_conversation.turns (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    conversation_revision bigint NOT NULL CHECK (conversation_revision>0),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    message_id uuid NOT NULL UNIQUE,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160),
    input_hash text NOT NULL CHECK (input_hash ~ '^[a-f0-9]{64}$'),
    status text NOT NULL CHECK (status IN ('accepted','cancelled')),
    revision bigint NOT NULL CHECK (revision>0),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL CHECK (updated_at>=created_at),
    payload jsonb NOT NULL,
    UNIQUE (conversation_id,key),
    FOREIGN KEY (conversation_id,conversation_revision)
        REFERENCES platform_conversation.conversation_revisions(conversation_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'conversation_revision')::bigint=conversation_revision
        AND (payload->>'owner_id')::uuid=owner_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash AND (payload->>'message_id')::uuid=message_id
        AND payload->>'idempotency_key'=key AND payload->>'input_hash'=input_hash
        AND payload->>'status'=status AND (payload->>'revision')::bigint=revision
        AND (payload->>'created_at')::timestamptz=created_at
        AND (payload->>'updated_at')::timestamptz=updated_at) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_conversation.messages (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    turn_id uuid NOT NULL UNIQUE REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (turn_id,id),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'owner_id')::uuid=owner_id
        AND payload->>'role'='user' AND char_length(payload->>'text') BETWEEN 1 AND 16000
        AND payload->>'text' ~ '[^[:space:]]') IS TRUE)
);
CREATE INDEX IF NOT EXISTS conversation_message_order ON platform_conversation.messages(conversation_id,sequence);
CREATE TABLE IF NOT EXISTS platform_conversation.turn_revisions (
    turn_id uuid NOT NULL REFERENCES platform_conversation.turns(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    input_hash text NOT NULL CHECK (input_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    PRIMARY KEY (turn_id,revision),
    CHECK (((payload->>'id')::uuid=turn_id AND (payload->>'revision')::bigint=revision
        AND (payload->>'owner_id')::uuid=owner_id AND payload->>'input_hash'=input_hash) IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_conversation.turns'::regclass AND conname='turn_message_fk') THEN
        ALTER TABLE platform_conversation.turns ADD CONSTRAINT turn_message_fk
        FOREIGN KEY (id,message_id) REFERENCES platform_conversation.messages(turn_id,id)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_conversation.turns'::regclass AND conname='turn_current_revision_fk') THEN
        ALTER TABLE platform_conversation.turns ADD CONSTRAINT turn_current_revision_fk
        FOREIGN KEY (id,revision) REFERENCES platform_conversation.turn_revisions(turn_id,revision)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_conversation.turn_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    turn_id uuid NOT NULL,
    revision bigint NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (turn_id,revision),
    FOREIGN KEY (turn_id,revision)
        REFERENCES platform_conversation.turn_revisions(turn_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'turn_id')::uuid=turn_id
        AND (payload->>'revision')::bigint=revision AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation' IN ('turn.accepted','turn.cancelled')) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_conversation.turn_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.status<>'accepted' OR NEW.revision<>1 OR NEW.created_at<>NEW.updated_at THEN
            RAISE EXCEPTION 'initial accepted turn required' USING ERRCODE='23514';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads
            WHERE id=NEW.conversation_id AND revision=NEW.conversation_revision AND status='active'
            AND owner_id=NEW.owner_id AND agent_version_id=NEW.agent_version_id AND agent_hash=NEW.agent_hash) THEN
            RAISE EXCEPTION 'current active conversation source required' USING ERRCODE='23514';
        END IF;
    ELSIF OLD.status<>'accepted' OR NEW.status<>'cancelled' OR NEW.revision<>OLD.revision+1
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'invalid turn revision transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.message_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turns
        WHERE id=NEW.turn_id AND message_id=NEW.id AND conversation_id=NEW.conversation_id
        AND owner_id=NEW.owner_id AND revision=1 AND status='accepted'
        AND created_at=(NEW.payload->>'created_at')::timestamptz) THEN
        RAISE EXCEPTION 'message source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.turn_revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turns
        WHERE id=NEW.turn_id AND revision=NEW.revision AND owner_id=NEW.owner_id
        AND input_hash=NEW.input_hash AND payload=NEW.payload) THEN
        RAISE EXCEPTION 'turn revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.turn_event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.turn_revisions
        WHERE turn_id=NEW.turn_id AND revision=NEW.revision AND owner_id=NEW.actor_id
        AND payload->>'trace_id'=NEW.payload->>'trace_id'
        AND ((revision=1 AND payload->>'status'='accepted' AND NEW.payload->>'operation'='turn.accepted')
            OR (revision>1 AND payload->>'status'='cancelled' AND NEW.payload->>'operation'='turn.cancelled'))) THEN
        RAISE EXCEPTION 'turn event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER turn_source BEFORE INSERT OR UPDATE ON platform_conversation.turns
FOR EACH ROW EXECUTE FUNCTION platform_conversation.turn_source_guard();
CREATE OR REPLACE TRIGGER turn_delete BEFORE DELETE ON platform_conversation.turns
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER turn_truncate BEFORE TRUNCATE ON platform_conversation.turns
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER message_source BEFORE INSERT ON platform_conversation.messages
FOR EACH ROW EXECUTE FUNCTION platform_conversation.message_source_guard();
CREATE OR REPLACE TRIGGER message_change BEFORE UPDATE OR DELETE ON platform_conversation.messages
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER message_truncate BEFORE TRUNCATE ON platform_conversation.messages
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER turn_revision_source BEFORE INSERT ON platform_conversation.turn_revisions
FOR EACH ROW EXECUTE FUNCTION platform_conversation.turn_revision_guard();
CREATE OR REPLACE TRIGGER turn_revision_change BEFORE UPDATE OR DELETE ON platform_conversation.turn_revisions
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER turn_revision_truncate BEFORE TRUNCATE ON platform_conversation.turn_revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER turn_event_source BEFORE INSERT ON platform_conversation.turn_outbox
FOR EACH ROW EXECUTE FUNCTION platform_conversation.turn_event_guard();
CREATE OR REPLACE TRIGGER turn_event_change BEFORE UPDATE OR DELETE ON platform_conversation.turn_outbox
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER turn_event_truncate BEFORE TRUNCATE ON platform_conversation.turn_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
