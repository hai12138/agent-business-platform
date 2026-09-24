CREATE SCHEMA IF NOT EXISTS platform_conversation;
CREATE TABLE IF NOT EXISTS platform_conversation.heads (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    configuration_id uuid NOT NULL,
    entry_revision bigint NOT NULL CHECK (entry_revision>0),
    entry_digest text NOT NULL CHECK (entry_digest ~ '^[a-f0-9]{64}$'),
    mode text NOT NULL CHECK (mode IN ('candidate_test','runtime')),
    channel text NOT NULL CHECK (channel IN ('web','h5')),
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160),
    request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
    status text NOT NULL CHECK (status IN ('active','archived')),
    revision bigint NOT NULL CHECK (revision>0),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL CHECK (updated_at>=created_at),
    payload jsonb NOT NULL,
    UNIQUE (owner_id,key),
    FOREIGN KEY (configuration_id,entry_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'agent_hash'=agent_hash AND (payload->>'configuration_id')::uuid=configuration_id
        AND (payload->>'entry_revision')::bigint=entry_revision AND payload->>'entry_digest'=entry_digest
        AND payload->>'mode'=mode AND payload->>'channel'=channel AND payload->>'title'=title
        AND payload->>'idempotency_key'=key AND payload->>'request_hash'=request_hash
        AND payload->>'status'=status AND (payload->>'revision')::bigint=revision
        AND (payload->>'created_at')::timestamptz=created_at
        AND (payload->>'updated_at')::timestamptz=updated_at) IS TRUE)
);
CREATE INDEX IF NOT EXISTS conversation_owner_listing ON platform_conversation.heads(owner_id,created_at,id);
CREATE TABLE IF NOT EXISTS platform_conversation.conversation_revisions (
    conversation_id uuid NOT NULL REFERENCES platform_conversation.heads(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    PRIMARY KEY (conversation_id,revision),
    CHECK (((payload->>'id')::uuid=conversation_id AND (payload->>'revision')::bigint=revision
        AND (payload->>'owner_id')::uuid=owner_id AND payload->>'request_hash'=request_hash) IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_conversation.heads'::regclass AND conname='conversation_current_revision_fk') THEN
        ALTER TABLE platform_conversation.heads ADD CONSTRAINT conversation_current_revision_fk
        FOREIGN KEY (id,revision)
        REFERENCES platform_conversation.conversation_revisions(conversation_id,revision)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_conversation.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL,
    revision bigint NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE (conversation_id,revision),
    FOREIGN KEY (conversation_id,revision)
        REFERENCES platform_conversation.conversation_revisions(conversation_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'revision')::bigint=revision AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation' IN ('conversation.created','conversation.archived')) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_conversation.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'conversation history immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.head_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 OR NEW.status<>'active' OR NEW.created_at<>NEW.updated_at THEN
            RAISE EXCEPTION 'initial active conversation required' USING ERRCODE='23514';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_configurations
            WHERE id=NEW.configuration_id AND revision=NEW.entry_revision AND digest=NEW.entry_digest) THEN
            RAISE EXCEPTION 'current conversation entry source required' USING ERRCODE='23514';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM platform_agent.runtime_configuration_revisions
            WHERE configuration_id=NEW.configuration_id AND revision=NEW.entry_revision AND digest=NEW.entry_digest
            AND (payload->>'agent_id')::uuid=NEW.agent_id
            AND (payload->>'agent_version_id')::uuid=NEW.agent_version_id
            AND payload->>'agent_hash'=NEW.agent_hash AND payload->>'environment'='TEST'
            AND (payload->'policy'->'channels') ? NEW.channel)
            OR NOT EXISTS (SELECT 1 FROM platform_agent.versions
                WHERE id=NEW.agent_version_id AND agent_id=NEW.agent_id AND hash=NEW.agent_hash) THEN
            RAISE EXCEPTION 'conversation entry version mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF OLD.status<>'active' OR NEW.status<>'archived' OR NEW.revision<>OLD.revision+1
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'invalid conversation revision transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads
        WHERE id=NEW.conversation_id AND revision=NEW.revision AND owner_id=NEW.owner_id
        AND request_hash=NEW.request_hash AND payload=NEW.payload) THEN
        RAISE EXCEPTION 'conversation revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_conversation.event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.conversation_revisions
        WHERE conversation_id=NEW.conversation_id AND revision=NEW.revision AND owner_id=NEW.actor_id
        AND payload->>'trace_id'=NEW.payload->>'trace_id'
        AND ((revision=1 AND payload->>'status'='active' AND NEW.payload->>'operation'='conversation.created')
            OR (revision>1 AND payload->>'status'='archived' AND NEW.payload->>'operation'='conversation.archived'))) THEN
        RAISE EXCEPTION 'conversation event source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER conversation_head_source BEFORE INSERT OR UPDATE ON platform_conversation.heads
FOR EACH ROW EXECUTE FUNCTION platform_conversation.head_guard();
CREATE OR REPLACE TRIGGER conversation_head_delete BEFORE DELETE ON platform_conversation.heads
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER conversation_head_truncate BEFORE TRUNCATE ON platform_conversation.heads
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER conversation_revision_source BEFORE INSERT ON platform_conversation.conversation_revisions
FOR EACH ROW EXECUTE FUNCTION platform_conversation.revision_guard();
CREATE OR REPLACE TRIGGER conversation_revision_change BEFORE UPDATE OR DELETE ON platform_conversation.conversation_revisions
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER conversation_revision_truncate BEFORE TRUNCATE ON platform_conversation.conversation_revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER conversation_event_source BEFORE INSERT ON platform_conversation.outbox
FOR EACH ROW EXECUTE FUNCTION platform_conversation.event_guard();
CREATE OR REPLACE TRIGGER conversation_event_change BEFORE UPDATE OR DELETE ON platform_conversation.outbox
FOR EACH ROW EXECUTE FUNCTION platform_conversation.reject_change();
CREATE OR REPLACE TRIGGER conversation_event_truncate BEFORE TRUNCATE ON platform_conversation.outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_conversation.reject_change();
