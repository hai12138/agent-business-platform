-- Resolve only the owned source-column CHECK, validating its exact old or already-upgraded
-- expression. Metadata identifiers are quoted; no request data is interpolated into SQL.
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
        CHECK (source IN ('api','admin_test','conversation'));
END; $$;

CREATE TABLE IF NOT EXISTS platform_agent.action_executions (
    id uuid PRIMARY KEY,
    invocation_id uuid NOT NULL UNIQUE,
    offer_id uuid NOT NULL,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    command_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    instance_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE (id,invocation_id,command_id),
    FOREIGN KEY (invocation_id,offer_id) REFERENCES platform_agent.action_confirmations(id,offer_id) ON DELETE RESTRICT,
    FOREIGN KEY (command_id,invocation_id) REFERENCES platform_runtime.command_admissions(command_id,reference_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'invocation_id')::uuid=invocation_id
        AND (payload->>'offer_id')::uuid=offer_id AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'command_id')::uuid=command_id AND (payload->>'instance_id')::uuid=instance_id
        AND payload->>'integrity_hash'=integrity_hash
        AND payload->>'invocation_hash' ~ '^[a-f0-9]{64}$'
        AND payload->>'command_hash' ~ '^[a-f0-9]{64}$') IS TRUE)
);
CREATE TABLE IF NOT EXISTS platform_agent.action_execution_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    link_id uuid NOT NULL UNIQUE,
    invocation_id uuid NOT NULL UNIQUE,
    command_id uuid NOT NULL UNIQUE,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    FOREIGN KEY (link_id,invocation_id,command_id)
        REFERENCES platform_agent.action_executions(id,invocation_id,command_id) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'link_id')::uuid=link_id
        AND (payload->>'invocation_id')::uuid=invocation_id AND (payload->>'command_id')::uuid=command_id
        AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation'='conversation_action.enqueued') IS TRUE)
);
CREATE OR REPLACE FUNCTION platform_agent.action_execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_confirmations confirmation
        JOIN platform_agent.action_offers offer ON offer.id=confirmation.offer_id
        JOIN platform_runtime.commands command ON command.id=NEW.command_id
        JOIN platform_runtime.instances instance ON instance.id=NEW.instance_id
        JOIN platform_runtime.command_admissions admission ON admission.command_id=command.id
        WHERE confirmation.id=NEW.invocation_id AND confirmation.offer_id=NEW.offer_id
        AND confirmation.integrity_hash=NEW.payload->>'invocation_hash'
        AND confirmation.owner_id=NEW.owner_id AND command.actor_id=NEW.owner_id
        AND command.kind='start' AND command.state='pending' AND command.target_id=instance.id
        AND command.request_hash=NEW.payload->>'command_hash'
        AND command.key='conversation-action:'||confirmation.id::text
        AND command.trace_id=(confirmation.payload->>'trace_id')::uuid
        AND command.trace_id=(NEW.payload->>'trace_id')::uuid
        AND command.business_id=(offer.payload->'capability'->>'business_id')::uuid
        AND command.version_id=(offer.payload->'capability'->>'business_version_id')::uuid
        AND instance.business_id=command.business_id AND instance.version_id=command.version_id
        AND instance.source='conversation' AND instance.applicant_id=NEW.owner_id
        AND instance.deployment_id=offer.deployment_id
        AND instance.fields=offer.payload->'request'->'fields'
        AND admission.authority='conversation_action' AND admission.reference_id=confirmation.id) THEN
        RAISE EXCEPTION 'conversation Action execution source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_runtime.conversation_start_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.source='conversation' AND NOT EXISTS (
        SELECT 1 FROM platform_agent.action_executions execution
        JOIN platform_agent.action_confirmations confirmation ON confirmation.id=execution.invocation_id
        JOIN platform_agent.action_offers offer ON offer.id=confirmation.offer_id
        JOIN platform_runtime.commands command ON command.id=execution.command_id
        JOIN platform_runtime.command_admissions admission ON admission.command_id=command.id
        WHERE execution.instance_id=NEW.id AND command.target_id=NEW.id AND command.kind='start'
        AND command.state='pending' AND command.actor_id=NEW.applicant_id
        AND command.business_id=NEW.business_id AND command.version_id=NEW.version_id
        AND command.key='conversation-action:'||confirmation.id::text
        AND execution.owner_id=NEW.applicant_id AND confirmation.owner_id=NEW.applicant_id
        AND execution.offer_id=offer.id AND execution.payload->>'invocation_hash'=confirmation.integrity_hash
        AND command.request_hash=execution.payload->>'command_hash'
        AND offer.deployment_id=NEW.deployment_id AND NEW.fields=offer.payload->'request'->'fields'
        AND (offer.payload->'capability'->>'business_id')::uuid=NEW.business_id
        AND (offer.payload->'capability'->>'business_version_id')::uuid=NEW.version_id
        AND admission.authority='conversation_action' AND admission.reference_id=confirmation.id
    ) THEN
        RAISE EXCEPTION 'stored confirmed Conversation start association required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_agent.action_execution_event_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_executions
        WHERE id=NEW.link_id AND invocation_id=NEW.invocation_id AND command_id=NEW.command_id
        AND owner_id=NEW.actor_id AND payload->>'trace_id'=NEW.payload->>'trace_id') THEN
        RAISE EXCEPTION 'conversation Action execution event mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS conversation_start_association ON platform_runtime.instances;
CREATE CONSTRAINT TRIGGER conversation_start_association AFTER INSERT ON platform_runtime.instances
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_runtime.conversation_start_guard();
CREATE OR REPLACE TRIGGER action_execution_source BEFORE INSERT ON platform_agent.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_execution_source_guard();
CREATE OR REPLACE TRIGGER action_execution_change BEFORE UPDATE OR DELETE ON platform_agent.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_execution_truncate BEFORE TRUNCATE ON platform_agent.action_executions
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_execution_event_source BEFORE INSERT ON platform_agent.action_execution_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_execution_event_guard();
CREATE OR REPLACE TRIGGER action_execution_event_change BEFORE UPDATE OR DELETE ON platform_agent.action_execution_outbox
FOR EACH ROW EXECUTE FUNCTION platform_agent.reject_change();
CREATE OR REPLACE TRIGGER action_execution_event_truncate BEFORE TRUNCATE ON platform_agent.action_execution_outbox
FOR EACH STATEMENT EXECUTE FUNCTION platform_agent.reject_change();
