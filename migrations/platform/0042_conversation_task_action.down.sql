-- Operational downgrade never erases a Task offer/confirmation or weakens its stored cause.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.action_offers WHERE task_id IS NOT NULL)
        OR EXISTS (SELECT 1 FROM platform_agent.action_executions WHERE operation='task_action') THEN
        RAISE EXCEPTION 'retain Conversation Task Action facts' USING ERRCODE='P1004';
    END IF;
END; $$;
DROP TRIGGER conversation_task_association ON platform_runtime.command_admissions;
DROP TRIGGER task_action_execution_source ON platform_agent.action_executions;
DROP TRIGGER action_execution_operation ON platform_agent.action_executions;
DROP FUNCTION platform_agent.conversation_task_admission_guard() RESTRICT;
DROP FUNCTION platform_agent.task_action_execution_source_guard() RESTRICT;
DROP FUNCTION platform_agent.action_execution_operation_guard() RESTRICT;
CREATE OR REPLACE TRIGGER action_execution_source BEFORE INSERT ON platform_agent.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_execution_source_guard();
DROP INDEX platform_agent.action_execution_start_instance;
ALTER TABLE platform_agent.action_executions DROP COLUMN operation RESTRICT;
ALTER TABLE platform_agent.action_executions ADD CONSTRAINT action_executions_instance_id_key
    UNIQUE (instance_id);
DROP TRIGGER task_action_confirmation_source ON platform_agent.action_confirmations;
DROP TRIGGER task_action_offer_source ON platform_agent.action_offers;
DROP FUNCTION platform_agent.task_action_confirmation_source_guard() RESTRICT;
DROP FUNCTION platform_agent.task_action_offer_source_guard() RESTRICT;
ALTER TABLE platform_agent.action_offers DROP CONSTRAINT action_offer_payload;
ALTER TABLE platform_agent.action_offers DROP COLUMN task_id RESTRICT;
ALTER TABLE platform_agent.action_offers ADD CONSTRAINT action_offers_check CHECK (
    ((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
    AND (payload->>'conversation_revision')::bigint=conversation_revision
    AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'response_id')::uuid=response_id
    AND payload->>'response_hash'=response_hash AND (payload->>'owner_id')::uuid=owner_id
    AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
    AND (payload->'capability'->>'publication_id')::uuid=publication_id
    AND (payload->'request'->>'publication_id')::uuid=publication_id
    AND (payload->'request'->>'expected_conversation_revision')::bigint=conversation_revision
    AND (payload->'request'->'target'->>'deployment_id')::uuid=deployment_id
    AND payload->'request'->'target'->>'kind'='start'
    AND jsonb_typeof(payload->'request'->'fields')='object'
    AND payload->'request'->>'idempotency_key'=key
    AND payload->>'integrity_hash'=integrity_hash
    AND payload->>'projection_hash' ~ '^[a-f0-9]{64}$'
    AND payload->>'request_hash' ~ '^[a-f0-9]{64}$') IS TRUE
);
CREATE OR REPLACE TRIGGER action_offer_source BEFORE INSERT ON platform_agent.action_offers
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_offer_source_guard();
