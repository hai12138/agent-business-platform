-- Extend only owned Conversation offers. Existing Start payloads/hashes and Runtime facts remain.
ALTER TABLE platform_agent.action_offers ADD COLUMN IF NOT EXISTS task_id uuid
    REFERENCES platform_runtime.human_tasks(id) ON DELETE RESTRICT;

-- Ask PostgreSQL to canonicalize the exact frozen and extended expressions, then compare the
-- owning table's single payload CHECK. Never drop an unknown/mutated contract by guessed name.
CREATE TEMP TABLE abp_0042_expected_offer (LIKE platform_agent.action_offers) ON COMMIT DROP;
ALTER TABLE abp_0042_expected_offer ADD CONSTRAINT frozen_start_contract CHECK (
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
ALTER TABLE abp_0042_expected_offer ADD CONSTRAINT extended_task_contract CHECK (
    ((payload->>'id')::uuid=id AND (payload->>'conversation_id')::uuid=conversation_id
    AND (payload->>'conversation_revision')::bigint=conversation_revision
    AND (payload->>'turn_id')::uuid=turn_id AND (payload->>'response_id')::uuid=response_id
    AND payload->>'response_hash'=response_hash AND (payload->>'owner_id')::uuid=owner_id
    AND (payload->>'agent_version_id')::uuid=agent_version_id AND payload->>'agent_hash'=agent_hash
    AND (payload->'capability'->>'publication_id')::uuid=publication_id
    AND (payload->'request'->>'publication_id')::uuid=publication_id
    AND (payload->'request'->>'expected_conversation_revision')::bigint=conversation_revision
    AND ((payload->'request'->'target'->>'kind'='start' AND task_id IS NULL
        AND (payload->'request'->'target'->>'deployment_id')::uuid=deployment_id)
        OR (payload->'request'->'target'->>'kind'='task_action' AND task_id IS NOT NULL
        AND (payload->'request'->'target'->>'task_id')::uuid=task_id
        AND (payload->'request'->>'expected_task_revision')::bigint>0))
    AND jsonb_typeof(payload->'request'->'fields')='object'
    AND payload->'request'->>'idempotency_key'=key
    AND payload->>'integrity_hash'=integrity_hash
    AND payload->>'projection_hash' ~ '^[a-f0-9]{64}$'
    AND payload->>'request_hash' ~ '^[a-f0-9]{64}$') IS TRUE
);
DO $$
DECLARE names text[]; expressions text[]; frozen_expression text; extended_expression text;
BEGIN
    SELECT pg_get_expr(conbin,conrelid) INTO frozen_expression FROM pg_constraint
        WHERE conrelid='abp_0042_expected_offer'::regclass AND conname='frozen_start_contract';
    SELECT pg_get_expr(conbin,conrelid) INTO extended_expression FROM pg_constraint
        WHERE conrelid='abp_0042_expected_offer'::regclass AND conname='extended_task_contract';
    SELECT array_agg(c.conname::text),array_agg(pg_get_expr(c.conbin,c.conrelid))
        INTO names,expressions FROM pg_constraint c
        WHERE c.conrelid='platform_agent.action_offers'::regclass AND c.contype='c'
        AND (SELECT attnum FROM pg_attribute WHERE attrelid=c.conrelid
            AND attname='payload' AND NOT attisdropped)=ANY(c.conkey);
    IF cardinality(names) IS DISTINCT FROM 1 OR
        (expressions[1] IS DISTINCT FROM frozen_expression
            AND expressions[1] IS DISTINCT FROM extended_expression) THEN
        RAISE EXCEPTION 'unexpected Conversation Action offer contract' USING ERRCODE='23514';
    END IF;
    EXECUTE format('ALTER TABLE platform_agent.action_offers DROP CONSTRAINT %I',names[1]);
    -- Expression comes exclusively from the fixed owned temporary contract above.
    EXECUTE format('ALTER TABLE platform_agent.action_offers ADD CONSTRAINT action_offer_payload CHECK (%s)',extended_expression);
END; $$;

-- Preserve the frozen Start source implementation. Task rows must pass a separate complete
-- source check, never simply skip the Start guard on the strength of a caller's kind tag.
CREATE OR REPLACE TRIGGER action_offer_source BEFORE INSERT ON platform_agent.action_offers
FOR EACH ROW WHEN (NEW.payload->'request'->'target'->>'kind'='start')
EXECUTE FUNCTION platform_agent.action_offer_source_guard();
CREATE OR REPLACE FUNCTION platform_agent.task_action_offer_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.heads head
        JOIN platform_conversation.turns turn ON turn.conversation_id=head.id
        JOIN platform_conversation.assistant_responses response ON response.turn_id=turn.id
        WHERE head.id=NEW.conversation_id AND head.status='active' AND head.owner_id=NEW.owner_id
        AND head.revision=NEW.conversation_revision AND head.agent_version_id=NEW.agent_version_id
        AND head.agent_hash=NEW.agent_hash AND turn.id=NEW.turn_id AND turn.status='completed'
        AND turn.owner_id=NEW.owner_id AND turn.agent_version_id=NEW.agent_version_id
        AND response.id=NEW.response_id AND response.integrity_hash=NEW.response_hash
        AND response.payload->'decision'->>'outcome' IN ('single_match','ambiguous')
        AND response.payload->'decision'->'requires_confirmation'='true'::jsonb
        AND EXISTS (SELECT 1 FROM jsonb_array_elements(response.payload->'decision'->'choices') choice
            WHERE choice->>'kind'='Action' AND choice->'reference'=NEW.payload->'capability')) THEN
        RAISE EXCEPTION 'conversation Task offer source mismatch' USING ERRCODE='23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_agent.version_capabilities selected
        JOIN platform_agent.versions version ON version.id=selected.version_id
        JOIN platform_publication.publications publication ON publication.id=selected.publication_id
        JOIN platform_publication.candidates candidate ON candidate.id=publication.candidate_id
        JOIN platform_runtime.human_tasks task ON task.id=NEW.task_id
        JOIN platform_runtime.instances instance ON instance.id=task.instance_id
        JOIN platform_runtime.deployments deployment ON deployment.id=instance.deployment_id
        WHERE selected.version_id=NEW.agent_version_id AND version.hash=NEW.agent_hash
        AND selected.publication_id=NEW.publication_id AND selected.payload=NEW.payload->'capability'
        AND candidate.id=(NEW.payload->'capability'->>'candidate_id')::uuid
        AND candidate.digest=NEW.payload->'capability'->>'digest'
        AND candidate.business_id=(NEW.payload->'capability'->>'business_id')::uuid
        AND candidate.business_version_id=(NEW.payload->'capability'->>'business_version_id')::uuid
        AND candidate.payload->>'business_hash'=NEW.payload->'capability'->>'business_hash'
        AND candidate.payload->'declaration'->>'kind'='Action'
        AND candidate.payload->'declaration'->>'version'=NEW.payload->'capability'->>'capability_version'
        AND candidate.payload->'mapping'->>'operation'='task_action'
        AND candidate.payload->'mapping'->>'node_id'=task.node_id
        AND candidate.payload->'mapping'->>'task_action' IS NOT NULL
        AND task.revision=(NEW.payload->'request'->>'expected_task_revision')::bigint
        AND task.state IN ('unclaimed','assigned','in_progress') AND task.pending_command_id IS NULL
        AND instance.workflow_state='running' AND instance.business_id=candidate.business_id
        AND instance.version_id=candidate.business_version_id AND deployment.id=NEW.deployment_id
        AND deployment.business_id=candidate.business_id AND deployment.version_id=candidate.business_version_id
        AND deployment.snapshot_hash=candidate.payload->>'business_hash'
        AND deployment.environment='TEST' AND deployment.definition_id IS NOT NULL
        AND deployment.engine_deployment_id IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM jsonb_object_keys(NEW.payload->'request'->'fields') field
            WHERE NOT candidate.payload->'declaration'->'input_fields' ? field)) THEN
        RAISE EXCEPTION 'conversation Task offer target mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER task_action_offer_source BEFORE INSERT ON platform_agent.action_offers
FOR EACH ROW WHEN (NEW.payload->'request'->'target'->>'kind'='task_action')
EXECUTE FUNCTION platform_agent.task_action_offer_source_guard();

CREATE OR REPLACE FUNCTION platform_agent.task_action_confirmation_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE task_identifier uuid; expected_revision bigint;
BEGIN
    SELECT task_id,(payload->'request'->>'expected_task_revision')::bigint
        INTO task_identifier,expected_revision FROM platform_agent.action_offers WHERE id=NEW.offer_id;
    IF task_identifier IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_runtime.human_tasks task
        JOIN platform_runtime.instances instance ON instance.id=task.instance_id
        WHERE task.id=task_identifier AND task.revision=expected_revision
        AND task.state IN ('unclaimed','assigned','in_progress') AND task.pending_command_id IS NULL
        AND instance.workflow_state='running'
    ) THEN
        RAISE EXCEPTION 'conversation Task confirmation revision mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER task_action_confirmation_source
BEFORE INSERT ON platform_agent.action_confirmations
FOR EACH ROW EXECUTE FUNCTION platform_agent.task_action_confirmation_source_guard();

-- Operation is a relational discriminator, not a new field in immutable Start link payloads.
ALTER TABLE platform_agent.action_executions ADD COLUMN IF NOT EXISTS operation text
    NOT NULL DEFAULT 'start' CHECK (operation IN ('start','task_action'));
CREATE UNIQUE INDEX IF NOT EXISTS action_execution_start_instance
    ON platform_agent.action_executions(instance_id) WHERE operation='start';
DO $$
DECLARE names text[]; instance_attribute smallint;
BEGIN
    SELECT attnum INTO instance_attribute FROM pg_attribute
        WHERE attrelid='platform_agent.action_executions'::regclass AND attname='instance_id'
        AND NOT attisdropped;
    IF NOT EXISTS (SELECT 1 FROM pg_index index
        WHERE index.indexrelid='platform_agent.action_execution_start_instance'::regclass
        AND index.indrelid='platform_agent.action_executions'::regclass
        AND index.indisunique AND index.indisvalid AND index.indnatts=1
        AND index.indkey[0]=instance_attribute
        AND regexp_replace(replace(pg_get_expr(index.indpred,index.indrelid),'::text',''),
            '[[:space:]()]','','g')='operation=''start''') THEN
        RAISE EXCEPTION 'unexpected Conversation Start instance uniqueness' USING ERRCODE='23514';
    END IF;
    SELECT array_agg(conname::text) INTO names FROM pg_constraint
        WHERE conrelid='platform_agent.action_executions'::regclass AND contype='u'
        AND conkey=ARRAY[instance_attribute];
    IF cardinality(names)>1 THEN
        RAISE EXCEPTION 'unexpected Conversation instance uniqueness' USING ERRCODE='23514';
    END IF;
    IF cardinality(names)=1 THEN
        EXECUTE format('ALTER TABLE platform_agent.action_executions DROP CONSTRAINT %I',names[1]);
    END IF;
END; $$;

-- The old Start guard assumed all offers were Start. Keep its full implementation and add
-- a discriminator source check so a Task confirmation cannot be relabelled as a Start.
CREATE OR REPLACE FUNCTION platform_agent.action_execution_operation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_confirmations confirmation
        JOIN platform_agent.action_offers offer ON offer.id=confirmation.offer_id
        JOIN platform_runtime.commands command ON command.id=NEW.command_id
        WHERE confirmation.id=NEW.invocation_id AND offer.id=NEW.offer_id
        AND offer.payload->'request'->'target'->>'kind'=NEW.operation
        AND ((NEW.operation='start' AND offer.task_id IS NULL AND command.kind='start')
            OR (NEW.operation='task_action' AND offer.task_id IS NOT NULL AND command.kind='task'))
    ) THEN
        RAISE EXCEPTION 'conversation Action operation source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER action_execution_operation BEFORE INSERT ON platform_agent.action_executions
FOR EACH ROW EXECUTE FUNCTION platform_agent.action_execution_operation_guard();
CREATE OR REPLACE TRIGGER action_execution_source BEFORE INSERT ON platform_agent.action_executions
FOR EACH ROW WHEN (NEW.operation='start') EXECUTE FUNCTION platform_agent.action_execution_source_guard();

CREATE OR REPLACE FUNCTION platform_agent.task_action_execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_agent.action_confirmations confirmation
        JOIN platform_agent.action_offers offer ON offer.id=confirmation.offer_id
        JOIN platform_publication.publications publication ON publication.id=offer.publication_id
        JOIN platform_publication.candidates candidate ON candidate.id=publication.candidate_id
        JOIN platform_runtime.commands command ON command.id=NEW.command_id
        JOIN platform_runtime.task_commands task_command ON task_command.id=command.id
        JOIN platform_runtime.human_tasks task ON task.id=task_command.task_id
        JOIN platform_runtime.instances instance ON instance.id=task_command.instance_id
        JOIN platform_runtime.deployments deployment ON deployment.id=instance.deployment_id
        JOIN platform_runtime.command_admissions admission ON admission.command_id=command.id
        WHERE confirmation.id=NEW.invocation_id AND confirmation.offer_id=NEW.offer_id
        AND confirmation.integrity_hash=NEW.payload->>'invocation_hash'
        AND confirmation.owner_id=NEW.owner_id AND offer.owner_id=NEW.owner_id
        AND command.actor_id=NEW.owner_id AND command.kind='task' AND command.state='pending'
        AND command.target_id=offer.task_id AND task.id=offer.task_id
        AND task.instance_id=instance.id AND instance.id=NEW.instance_id
        AND command.request_hash=NEW.payload->>'command_hash'
        AND command.key='conversation-action:'||confirmation.id::text
        AND command.trace_id=(confirmation.payload->>'trace_id')::uuid
        AND command.trace_id=(NEW.payload->>'trace_id')::uuid
        AND command.business_id=(offer.payload->'capability'->>'business_id')::uuid
        AND command.version_id=(offer.payload->'capability'->>'business_version_id')::uuid
        AND instance.business_id=command.business_id AND instance.version_id=command.version_id
        AND instance.deployment_id=offer.deployment_id AND instance.workflow_state='running'
        AND deployment.snapshot_hash=offer.payload->'capability'->>'business_hash'
        AND deployment.environment='TEST'
        AND candidate.id=(offer.payload->'capability'->>'candidate_id')::uuid
        AND candidate.digest=offer.payload->'capability'->>'digest'
        AND candidate.business_id=command.business_id AND candidate.business_version_id=command.version_id
        AND candidate.payload->'mapping'->>'operation'='task_action'
        AND candidate.payload->'mapping'->>'node_id'=task.node_id
        AND candidate.payload->'mapping'->>'task_action' IS NOT NULL
        AND task.pending_command_id=command.id
        AND task.revision=(offer.payload->'request'->>'expected_task_revision')::bigint+1
        AND (task_command.payload->>'id')::uuid=command.id
        AND (task_command.payload->>'instance_id')::uuid=instance.id
        AND (task_command.payload->>'instance_revision')::bigint=instance.revision
        AND (task_command.payload->'before'->>'id')::uuid=task.id
        AND (task_command.payload->'before'->>'instance_id')::uuid=instance.id
        AND task_command.payload->'before'->>'engine_task_id'=task.engine_task_id
        AND task_command.payload->'before'->>'node_id'=task.node_id
        AND task_command.payload->'before'->>'state'=task.state
        AND task_command.payload->'before'->'pending_command_id'='null'::jsonb
        AND task_command.payload->'before'->'candidate_ids'=to_jsonb(task.candidate_ids)
        AND task_command.payload->'before'->'participants'=(
            SELECT coalesce(jsonb_agg(to_jsonb(participant)-'task_id'
                ORDER BY participant."order",participant.id),'[]'::jsonb)
            FROM platform_runtime.task_participants participant WHERE participant.task_id=task.id)
        AND (task_command.payload->'before'->>'revision')::bigint=task.revision-1
        AND task_command.payload->'request'=jsonb_build_object(
            'action',candidate.payload->'mapping'->'task_action',
            'expected_revision',offer.payload->'request'->'expected_task_revision',
            'idempotency_key',command.key,'confirmed',true,
            'target_user_id',offer.payload->'request'->'target_user_id',
            'comment',offer.payload->'request'->'comment','fields',offer.payload->'request'->'fields')
        AND task_command.payload->'fields'=instance.fields||(offer.payload->'request'->'fields')
        AND admission.authority='conversation_action' AND admission.reference_id=confirmation.id
    ) THEN
        RAISE EXCEPTION 'conversation Task execution source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE TRIGGER task_action_execution_source BEFORE INSERT ON platform_agent.action_executions
FOR EACH ROW WHEN (NEW.operation='task_action')
EXECUTE FUNCTION platform_agent.task_action_execution_source_guard();

CREATE OR REPLACE FUNCTION platform_agent.conversation_task_admission_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.authority='conversation_action'
        AND EXISTS (SELECT 1 FROM platform_runtime.commands WHERE id=NEW.command_id AND kind='task')
        AND NOT EXISTS (SELECT 1 FROM platform_agent.action_executions execution
            WHERE execution.command_id=NEW.command_id AND execution.invocation_id=NEW.reference_id
            AND execution.operation='task_action') THEN
        RAISE EXCEPTION 'stored confirmed Conversation Task association required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS conversation_task_association ON platform_runtime.command_admissions;
CREATE CONSTRAINT TRIGGER conversation_task_association AFTER INSERT ON platform_runtime.command_admissions
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_agent.conversation_task_admission_guard();
