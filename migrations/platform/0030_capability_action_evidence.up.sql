CREATE TABLE IF NOT EXISTS platform_publication.action_executions (
    id uuid PRIMARY KEY,
    intent_id uuid NOT NULL UNIQUE,
    candidate_id uuid NOT NULL,
    digest text NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    FOREIGN KEY (intent_id,candidate_id,digest) REFERENCES platform_publication.action_intents(id,candidate_id,digest),
    UNIQUE (id,candidate_id,digest),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'intent_id')::uuid=intent_id
        AND (payload->>'candidate_id')::uuid=candidate_id AND payload->>'digest'=digest
        AND (payload->>'actor_id')::uuid=actor_id AND payload->'receipt'->>'state'='succeeded') IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_publication.action_execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_publication.action_intents i
        JOIN platform_runtime.commands c ON c.id=i.command_id
        WHERE i.id=NEW.intent_id AND i.actor_id=NEW.actor_id AND c.state='succeeded'
        AND (NEW.payload->'receipt'->>'id')::uuid=c.id
        AND (NEW.payload->'receipt'->>'actor_id')::uuid=c.actor_id
        AND (NEW.payload->'receipt'->>'business_id')::uuid=c.business_id
        AND (NEW.payload->'receipt'->>'version_id')::uuid=c.version_id
        AND (NEW.payload->'receipt'->>'target_id')::uuid=c.target_id
        AND NEW.payload->'receipt'->>'kind'=c.kind
        AND NEW.payload->'receipt'->>'request_hash'=c.request_hash
        AND NEW.payload->'receipt'->>'key'=c.key
        AND (NEW.payload->'receipt'->>'revision')::bigint=c.revision
        AND (NEW.payload->'receipt'->>'trace_id')::uuid=c.trace_id
        AND (NEW.payload->'receipt'->>'created_at')::timestamptz=c.created_at
        AND (NEW.payload->'receipt'->>'updated_at')::timestamptz=c.updated_at
        AND (NEW.payload->'receipt'->>'error_code') IS NOT DISTINCT FROM c.error_code) THEN
        RAISE EXCEPTION 'successful matching action required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER action_execution_source BEFORE INSERT ON platform_publication.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.action_execution_source_guard();
CREATE TABLE IF NOT EXISTS platform_publication.execution_evidence (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL,
    digest text NOT NULL,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind IN ('query','action')),
    query_id uuid,
    action_id uuid,
    UNIQUE (id,candidate_id,digest),
    FOREIGN KEY (query_id,candidate_id,digest) REFERENCES platform_publication.query_executions(id,candidate_id,digest),
    FOREIGN KEY (action_id,candidate_id,digest) REFERENCES platform_publication.action_executions(id,candidate_id,digest),
    CHECK (((kind='query' AND query_id=id AND action_id IS NULL)
        OR (kind='action' AND action_id=id AND query_id IS NULL)) IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_publication.execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_publication.candidates
        WHERE id=NEW.candidate_id AND lower(payload->'declaration'->>'kind')=NEW.kind)
        OR NOT (EXISTS (SELECT 1 FROM platform_publication.query_executions
            WHERE id=NEW.query_id AND actor_id=NEW.actor_id)
        OR EXISTS (SELECT 1 FROM platform_publication.action_executions
            WHERE id=NEW.action_id AND actor_id=NEW.actor_id)) THEN
        RAISE EXCEPTION 'execution evidence source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER execution_source BEFORE INSERT ON platform_publication.execution_evidence
FOR EACH ROW EXECUTE FUNCTION platform_publication.execution_source_guard();
CREATE OR REPLACE FUNCTION platform_publication.register_query_execution() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO platform_publication.execution_evidence (id,candidate_id,digest,actor_id,kind,query_id)
    VALUES (NEW.id,NEW.candidate_id,NEW.digest,NEW.actor_id,'query',NEW.id);
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_publication.register_action_execution() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO platform_publication.execution_evidence (id,candidate_id,digest,actor_id,kind,action_id)
    VALUES (NEW.id,NEW.candidate_id,NEW.digest,NEW.actor_id,'action',NEW.id);
    RETURN NEW;
END; $$;
INSERT INTO platform_publication.execution_evidence (id,candidate_id,digest,actor_id,kind,query_id)
SELECT id,candidate_id,digest,actor_id,'query',id FROM platform_publication.query_executions
ON CONFLICT (id) DO NOTHING;
CREATE OR REPLACE TRIGGER query_execution_registry AFTER INSERT ON platform_publication.query_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.register_query_execution();
CREATE OR REPLACE TRIGGER action_execution_registry AFTER INSERT ON platform_publication.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.register_action_execution();
DO $$ DECLARE old_fk record; BEGIN
    FOR old_fk IN SELECT conname FROM pg_constraint
        WHERE conrelid='platform_publication.tests'::regclass
        AND confrelid='platform_publication.query_executions'::regclass AND contype='f'
    LOOP EXECUTE format('ALTER TABLE platform_publication.tests DROP CONSTRAINT %I',old_fk.conname); END LOOP;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='platform_publication.tests'::regclass
        AND conname='test_execution_evidence_fk') THEN
        ALTER TABLE platform_publication.tests ADD CONSTRAINT test_execution_evidence_fk
        FOREIGN KEY (execution_ref,candidate_id,digest) REFERENCES platform_publication.execution_evidence(id,candidate_id,digest);
    END IF;
END; $$;
CREATE OR REPLACE FUNCTION platform_publication.test_execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_publication.execution_evidence
        WHERE id=NEW.execution_ref AND actor_id=(NEW.payload->>'actor_id')::uuid) THEN
        RAISE EXCEPTION 'test execution actor mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER test_execution_source BEFORE INSERT ON platform_publication.tests
FOR EACH ROW EXECUTE FUNCTION platform_publication.test_execution_source_guard();
CREATE OR REPLACE TRIGGER action_execution_change BEFORE UPDATE OR DELETE ON platform_publication.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER action_execution_truncate BEFORE TRUNCATE ON platform_publication.action_executions
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER evidence_change BEFORE UPDATE OR DELETE ON platform_publication.execution_evidence
FOR EACH ROW EXECUTE FUNCTION platform_publication.reject_change();
CREATE OR REPLACE TRIGGER evidence_truncate BEFORE TRUNCATE ON platform_publication.execution_evidence
FOR EACH STATEMENT EXECUTE FUNCTION platform_publication.reject_change();
