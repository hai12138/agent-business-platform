-- Platform modeling conversations do not require a Business publication or Agent Version.
CREATE TABLE IF NOT EXISTS platform_business.analyst_conversations (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160),
    revision integer NOT NULL CHECK (revision>0),
    status text NOT NULL CHECK (status IN ('active','archived')),
    payload jsonb NOT NULL,
    UNIQUE (owner_id,key),
    UNIQUE (id,owner_id,business_id),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'business_id')::uuid=business_id AND payload->'request'->>'idempotency_key'=key
        AND (payload->>'revision')::integer=revision AND payload->>'status'=status
        AND payload->'request'->>'channel' IN ('web','h5')) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_business.analyst_turns (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    business_id uuid NOT NULL,
    business_revision integer NOT NULL CHECK (business_revision>0),
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160),
    revision integer NOT NULL CHECK (revision>0),
    status text NOT NULL CHECK (status IN ('accepted','generating','questions','proposal')),
    payload jsonb NOT NULL,
    message_id uuid GENERATED ALWAYS AS ((payload->>'message_id')::uuid) STORED NOT NULL UNIQUE,
    UNIQUE (conversation_id,key),
    UNIQUE (id,conversation_id,owner_id),
    FOREIGN KEY (conversation_id,owner_id,business_id)
        REFERENCES platform_business.analyst_conversations(id,owner_id,business_id) ON DELETE RESTRICT,
    FOREIGN KEY (business_id,business_revision)
        REFERENCES platform_business.revisions(business_id,number) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'owner_id')::uuid=owner_id AND (payload->>'business_id')::uuid=business_id
        AND (payload->'request'->>'expected_business_revision')::integer=business_revision
        AND payload->'request'->>'idempotency_key'=key AND (payload->>'revision')::integer=revision
        AND payload->>'status'=status AND payload->>'input_hash' ~ '^[a-f0-9]{64}$'
        AND payload->>'evidence_kind'='test_adapter') IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_business.analyst_conversation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 OR NEW.status<>'active' THEN
            RAISE EXCEPTION 'initial active Analyst conversation required' USING ERRCODE='23514';
        END IF;
    ELSIF OLD.status<>'active' OR NEW.status<>'archived' OR NEW.revision<>OLD.revision+1
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'immutable Analyst conversation source' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_business.businesses
        WHERE id=NEW.business_id AND owner_id=NEW.owner_id) THEN
        RAISE EXCEPTION 'Analyst owner must match the S2 Business owner' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER analyst_conversation_source BEFORE INSERT OR UPDATE ON platform_business.analyst_conversations
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_conversation_guard();
CREATE TABLE IF NOT EXISTS platform_business.analyst_turn_revisions (
    turn_id uuid NOT NULL REFERENCES platform_business.analyst_turns(id) ON DELETE RESTRICT,
    revision integer NOT NULL CHECK (revision>0),
    payload jsonb NOT NULL,
    PRIMARY KEY (turn_id,revision),
    CHECK (((payload->>'id')::uuid=turn_id AND (payload->>'revision')::integer=revision) IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_business.analyst_turns'::regclass AND conname='analyst_current_revision_fk') THEN
        ALTER TABLE platform_business.analyst_turns ADD CONSTRAINT analyst_current_revision_fk
        FOREIGN KEY (id,revision) REFERENCES platform_business.analyst_turn_revisions(turn_id,revision)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE TABLE IF NOT EXISTS platform_business.analyst_messages (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL,
    turn_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    role text NOT NULL CHECK (role IN ('user','assistant')),
    payload jsonb NOT NULL,
    UNIQUE (turn_id,role),
    UNIQUE (turn_id,id),
    FOREIGN KEY (turn_id,conversation_id,owner_id)
        REFERENCES platform_business.analyst_turns(id,conversation_id,owner_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'owner_id')::uuid=owner_id
        AND payload->>'role'=role AND char_length(payload->>'text') BETWEEN 1 AND 16000
        AND payload->>'text' ~ '[^[:space:]]') IS TRUE)
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid='platform_business.analyst_turns'::regclass AND conname='analyst_user_message_fk') THEN
        ALTER TABLE platform_business.analyst_turns ADD CONSTRAINT analyst_user_message_fk
        FOREIGN KEY (id,message_id) REFERENCES platform_business.analyst_messages(turn_id,id)
        DEFERRABLE INITIALLY DEFERRED;
    END IF;
END; $$;
CREATE INDEX IF NOT EXISTS analyst_message_order ON platform_business.analyst_messages(conversation_id,sequence);
CREATE TABLE IF NOT EXISTS platform_business.analyst_confirmations (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL,
    turn_id uuid NOT NULL,
    business_id uuid NOT NULL,
    proposal_id uuid NOT NULL REFERENCES platform_business.proposals(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL,
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 160),
    business_revision integer NOT NULL CHECK (business_revision>1),
    payload jsonb NOT NULL,
    UNIQUE (conversation_id,key),
    FOREIGN KEY (conversation_id,actor_id,business_id)
        REFERENCES platform_business.analyst_conversations(id,owner_id,business_id) ON DELETE RESTRICT,
    FOREIGN KEY (turn_id,conversation_id,actor_id)
        REFERENCES platform_business.analyst_turns(id,conversation_id,owner_id) ON DELETE RESTRICT,
    FOREIGN KEY (business_id,business_revision)
        REFERENCES platform_business.revisions(business_id,number) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
        AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'business_id')::uuid=business_id
        AND (payload->>'proposal_id')::uuid=proposal_id AND (payload->>'actor_id')::uuid=actor_id
        AND payload->'request'->>'idempotency_key'=key
        AND (payload->>'business_revision')::integer=business_revision) IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_business.analyst_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES platform_business.analyst_conversations(id) ON DELETE RESTRICT,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    turn_id uuid,
    revision integer,
    confirmation_id uuid UNIQUE REFERENCES platform_business.analyst_confirmations(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN ('analyst.created','analyst.accepted','analyst.generating','analyst.questions','analyst.proposal','analyst.confirmed')),
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (turn_id,revision),
    FOREIGN KEY (turn_id,revision) REFERENCES platform_business.analyst_turn_revisions(turn_id,revision) ON DELETE RESTRICT,
    CHECK ((turn_id IS NULL AND revision IS NULL AND confirmation_id IS NULL AND operation='analyst.created')
        OR (turn_id IS NOT NULL AND revision IS NOT NULL AND confirmation_id IS NULL
            AND operation IN ('analyst.accepted','analyst.generating','analyst.questions','analyst.proposal'))
        OR (turn_id IS NULL AND revision IS NULL AND confirmation_id IS NOT NULL AND operation='analyst.confirmed'))
);
CREATE UNIQUE INDEX IF NOT EXISTS analyst_created_event
ON platform_business.analyst_outbox(conversation_id) WHERE operation='analyst.created';
CREATE OR REPLACE FUNCTION platform_business.analyst_outbox_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE valid_source boolean;
BEGIN
    IF NEW.operation='analyst.created' THEN
        SELECT EXISTS (SELECT 1 FROM platform_business.analyst_conversations c
            WHERE c.id=NEW.conversation_id AND c.owner_id=NEW.owner_id
            AND (c.payload->>'trace_id')::uuid=NEW.trace_id) INTO valid_source;
    ELSIF NEW.operation='analyst.confirmed' THEN
        SELECT EXISTS (SELECT 1 FROM platform_business.analyst_confirmations c
            WHERE c.id=NEW.confirmation_id AND c.conversation_id=NEW.conversation_id
            AND c.actor_id=NEW.owner_id AND (c.payload->>'trace_id')::uuid=NEW.trace_id)
            INTO valid_source;
    ELSE
        SELECT EXISTS (SELECT 1 FROM platform_business.analyst_turn_revisions r
            JOIN platform_business.analyst_turns t ON t.id=r.turn_id
            WHERE r.turn_id=NEW.turn_id AND r.revision=NEW.revision
            AND t.conversation_id=NEW.conversation_id AND t.owner_id=NEW.owner_id
            AND (r.payload->>'trace_id')::uuid=NEW.trace_id
            AND NEW.operation='analyst.'||(r.payload->>'status')) INTO valid_source;
    END IF;
    IF valid_source IS NOT TRUE THEN
        RAISE EXCEPTION 'Analyst Outbox source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER analyst_outbox_source BEFORE INSERT ON platform_business.analyst_outbox
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_outbox_guard();
CREATE OR REPLACE FUNCTION platform_business.analyst_turn_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.status<>'accepted' OR NEW.revision<>1 OR NEW.payload->'job'<>'null'::jsonb
            OR NEW.payload->'questions'<>'[]'::jsonb OR NEW.payload->'result_hash'<>'null'::jsonb
            OR NEW.payload->'proposal_id'<>'null'::jsonb THEN
            RAISE EXCEPTION 'initial accepted Analyst turn required' USING ERRCODE='23514';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_conversations c
            JOIN platform_business.drafts d ON d.business_id=c.business_id
            WHERE c.id=NEW.conversation_id AND c.status='active'
            AND c.revision=(NEW.payload->'request'->>'expected_conversation_revision')::integer
            AND d.revision=NEW.business_revision) THEN
            RAISE EXCEPTION 'current Analyst source required' USING ERRCODE='23514';
        END IF;
    ELSE
        IF NEW.revision<>OLD.revision+1
            OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at','job','questions','proposal_id','result_hash'])
                IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at','job','questions','proposal_id','result_hash'])
            OR NOT ((OLD.status='accepted' AND NEW.status='generating'
                    AND NEW.payload->'job'<>'null'::jsonb AND NEW.payload->'questions'='[]'::jsonb
                    AND NEW.payload->'result_hash'='null'::jsonb AND NEW.payload->'proposal_id'='null'::jsonb)
                OR (OLD.status='generating' AND NEW.status='questions'
                    AND NEW.payload->'job'=OLD.payload->'job'
                    AND jsonb_array_length(NEW.payload->'questions') BETWEEN 1 AND 12
                    AND NEW.payload->'proposal_id'='null'::jsonb
                    AND NEW.payload->>'result_hash' ~ '^[a-f0-9]{64}$')
                OR (OLD.status='generating' AND NEW.status='proposal'
                    AND NEW.payload->'job'=OLD.payload->'job'
                    AND NEW.payload->'questions'='[]'::jsonb
                    AND NEW.payload->>'result_hash' ~ '^[a-f0-9]{64}$'
                    AND EXISTS (SELECT 1 FROM platform_business.proposals p
                        WHERE p.id=(NEW.payload->>'proposal_id')::uuid
                        AND p.business_id=NEW.business_id AND p.base_revision=NEW.business_revision
                        AND p.status='pending'))) THEN
            RAISE EXCEPTION 'invalid Analyst turn transition' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_business.analyst_revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_turns
        WHERE id=NEW.turn_id AND revision=NEW.revision AND payload=NEW.payload) THEN
        RAISE EXCEPTION 'Analyst turn revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_business.analyst_message_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_turns t
        WHERE t.id=NEW.turn_id AND ((NEW.role='user' AND t.status='accepted'
            AND (t.payload->>'message_id')::uuid=NEW.id AND t.payload->'request'->>'text'=NEW.payload->>'text')
        OR (NEW.role='assistant' AND t.status IN ('questions','proposal')))) THEN
        RAISE EXCEPTION 'Analyst message source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_business.analyst_confirmation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_business.proposals p
        JOIN platform_business.analyst_turns t ON t.id=NEW.turn_id
        WHERE p.id=NEW.proposal_id AND p.business_id=NEW.business_id AND p.status='confirmed'
        AND (NEW.payload->'request'->>'proposal_id')::uuid=p.id
        AND (NEW.payload->'request'->>'expected_conversation_revision')::integer
            =(t.payload->'request'->>'expected_conversation_revision')::integer
        AND p.base_revision=(NEW.payload->'request'->>'expected_business_revision')::integer
        AND NEW.business_revision=p.base_revision+1
        AND (t.payload->>'proposal_id')::uuid=p.id) THEN
        RAISE EXCEPTION 'Analyst confirmation source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER analyst_turn_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_turn_guard();
CREATE OR REPLACE TRIGGER analyst_revision_source BEFORE INSERT ON platform_business.analyst_turn_revisions
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_revision_guard();
CREATE OR REPLACE TRIGGER analyst_message_source BEFORE INSERT ON platform_business.analyst_messages
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_message_guard();
CREATE OR REPLACE TRIGGER analyst_confirmation_source BEFORE INSERT ON platform_business.analyst_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_confirmation_guard();
CREATE OR REPLACE TRIGGER analyst_confirmation_change BEFORE UPDATE OR DELETE ON platform_business.analyst_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_conversation_delete BEFORE DELETE ON platform_business.analyst_conversations
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_turn_delete BEFORE DELETE ON platform_business.analyst_turns
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_revision_change BEFORE UPDATE OR DELETE ON platform_business.analyst_turn_revisions
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_message_change BEFORE UPDATE OR DELETE ON platform_business.analyst_messages
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_outbox_change BEFORE UPDATE OR DELETE ON platform_business.analyst_outbox
FOR EACH ROW EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_conversation_truncate BEFORE TRUNCATE ON platform_business.analyst_conversations
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_turn_truncate BEFORE TRUNCATE ON platform_business.analyst_turns
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_revision_truncate BEFORE TRUNCATE ON platform_business.analyst_turn_revisions
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_message_truncate BEFORE TRUNCATE ON platform_business.analyst_messages
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_confirmation_truncate BEFORE TRUNCATE ON platform_business.analyst_confirmations
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
CREATE OR REPLACE TRIGGER analyst_outbox_truncate BEFORE TRUNCATE ON platform_business.analyst_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_business.reject_immutable_change();
