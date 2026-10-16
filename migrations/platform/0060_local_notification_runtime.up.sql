-- CR-S6-C5-001/003: own local execution records; no external notification effect.
CREATE TABLE platform_plugins.runtime_activation (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses(id) ON DELETE RESTRICT,
    version_id uuid NOT NULL REFERENCES platform_business.versions(id) ON DELETE RESTRICT,
    deployment_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.deployments(id) ON DELETE RESTRICT,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    canonical text NOT NULL,
    integrity_hash text NOT NULL,
    UNIQUE(actor_id,idempotency_key),
    CHECK (canonical::jsonb=payload-'integrity_hash'),
    CHECK (integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
    CHECK ((payload->>'integrity_hash'=integrity_hash AND payload->>'id'=id::text
        AND payload->>'business_id'=business_id::text AND payload->>'version_id'=version_id::text
        AND payload->>'deployment_id'=deployment_id::text AND payload->>'actor_id'=actor_id::text
        AND payload->>'trace_id'=trace_id::text AND payload->>'idempotency_key'=idempotency_key::text
        AND payload->>'request_digest'=request_digest AND (payload->>'created_at')::timestamptz=created_at
        AND payload->>'profile'='task-completed-local-notification.v1'
        AND jsonb_typeof(payload->'bindings')='array' AND jsonb_array_length(payload->'bindings') BETWEEN 1 AND 50) IS TRUE)
);
CREATE TABLE platform_plugins.runtime_occurrence (
    id uuid PRIMARY KEY,
    activation_id uuid NOT NULL REFERENCES platform_plugins.runtime_activation(id) ON DELETE RESTRICT,
    binding_id uuid NOT NULL,
    source_event_id uuid NOT NULL REFERENCES platform_runtime.events(id) ON DELETE RESTRICT,
    command_id uuid NOT NULL REFERENCES platform_runtime.task_commands(id) ON DELETE RESTRICT,
    instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id) ON DELETE RESTRICT,
    task_id uuid NOT NULL REFERENCES platform_runtime.human_tasks(id) ON DELETE RESTRICT,
    terminal_revision integer NOT NULL CHECK (terminal_revision>0),
    service_id uuid NOT NULL REFERENCES platform_identity.service_identities(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    canonical text NOT NULL,
    integrity_hash text NOT NULL,
    UNIQUE(activation_id,binding_id,task_id,command_id),
    CHECK (canonical::jsonb=payload-'integrity_hash'),
    CHECK (integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
    CHECK ((payload->>'integrity_hash'=integrity_hash AND payload->>'id'=id::text
        AND payload->>'activation_id'=activation_id::text AND payload->>'binding_id'=binding_id::text
        AND payload->>'source_event_id'=source_event_id::text AND payload->>'command_id'=command_id::text
        AND payload->>'instance_id'=instance_id::text AND payload->>'task_id'=task_id::text
        AND (payload->>'terminal_revision')::integer=terminal_revision AND payload->>'service_id'=service_id::text
        AND payload->>'trace_id'=trace_id::text AND (payload->>'created_at')::timestamptz=created_at) IS TRUE)
);
CREATE TABLE platform_plugins.notification_intent (
    id uuid PRIMARY KEY,
    occurrence_id uuid NOT NULL UNIQUE REFERENCES platform_plugins.runtime_occurrence(id) ON DELETE RESTRICT,
    channel_id uuid NOT NULL,
    channel_version integer NOT NULL,
    recipient_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    state text NOT NULL CHECK (state IN ('queued','blocked')),
    blocked_reason text,
    created_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    canonical text NOT NULL,
    integrity_hash text NOT NULL,
    FOREIGN KEY(channel_id,channel_version) REFERENCES platform_channel.channel_version(channel_id,version) ON DELETE RESTRICT,
    CHECK (((state='queued' AND blocked_reason IS NULL) OR (state='blocked' AND blocked_reason='recipient_access_denied')) IS TRUE),
    CHECK (canonical::jsonb=payload-'integrity_hash'),
    CHECK (integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
    CHECK ((payload->>'integrity_hash'=integrity_hash AND payload->>'id'=id::text
        AND payload->>'occurrence_id'=occurrence_id::text AND payload->>'channel_id'=channel_id::text
        AND (payload->>'channel_version')::integer=channel_version AND payload->>'recipient_id'=recipient_id::text
        AND payload->>'state'=state AND (payload->>'blocked_reason') IS NOT DISTINCT FROM blocked_reason
        AND (payload->>'created_at')::timestamptz=created_at) IS TRUE)
);
CREATE TABLE platform_plugins.runtime_outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    activation_id uuid NOT NULL REFERENCES platform_plugins.runtime_activation(id) ON DELETE RESTRICT,
    occurrence_id uuid UNIQUE REFERENCES platform_plugins.runtime_occurrence(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN ('activated','intent_recorded')),
    actor_id uuid NOT NULL,
    trace_id uuid NOT NULL,
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    CHECK ((operation='activated')=(occurrence_id IS NULL)),
    CHECK ((payload=jsonb_build_object('schema','local-notification-runtime.v1','id',id,
        'activation_id',activation_id,'occurrence_id',occurrence_id,'operation',operation,
        'actor_id',actor_id,'trace_id',trace_id)) IS TRUE)
);
CREATE UNIQUE INDEX runtime_activation_single_event ON platform_plugins.runtime_outbox(activation_id) WHERE operation='activated';

CREATE FUNCTION platform_plugins.runtime_activation_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d record; v record; BEGIN
    SELECT * INTO d FROM platform_runtime.deployments WHERE id=NEW.deployment_id;
    SELECT * INTO v FROM platform_business.versions WHERE id=NEW.version_id;
    IF d.id IS NULL OR v.id IS NULL OR d.business_id<>NEW.business_id OR d.version_id<>NEW.version_id
        OR d.definition_id IS NULL OR d.engine_deployment_id IS NULL OR d.environment<>'TEST'
        OR v.business_id<>NEW.business_id OR d.snapshot_hash<>v.hash
        OR NEW.payload->>'snapshot_hash' IS DISTINCT FROM v.hash
        OR v.snapshot->'blueprint'->>'schema_version' IS DISTINCT FROM '5'
        OR (SELECT jsonb_agg(b->'binding' ORDER BY n) FROM jsonb_array_elements(NEW.payload->'bindings') WITH ORDINALITY x(b,n))
            IS DISTINCT FROM v.snapshot->'blueprint'->'plugin_runtime'->'bindings' THEN
        RAISE EXCEPTION 'notification activation source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_plugins.runtime_occurrence_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a record; e record; c record; t record; i record; d record; action record; tc record; b jsonb; BEGIN
    SELECT * INTO a FROM platform_plugins.runtime_activation WHERE id=NEW.activation_id;
    SELECT x->'binding' INTO b FROM jsonb_array_elements(a.payload->'bindings') x WHERE x->'binding'->>'id'=NEW.binding_id::text;
    SELECT * INTO e FROM platform_runtime.events WHERE id=NEW.source_event_id;
    SELECT * INTO c FROM platform_runtime.commands WHERE id=NEW.command_id;
    SELECT * INTO tc FROM platform_runtime.task_commands WHERE id=NEW.command_id;
    SELECT * INTO t FROM platform_runtime.human_tasks WHERE id=NEW.task_id;
    SELECT * INTO i FROM platform_runtime.instances WHERE id=NEW.instance_id;
    SELECT * INTO d FROM platform_runtime.deployments WHERE id=a.deployment_id;
    SELECT * INTO action FROM platform_runtime.events WHERE id=e.cause_event_id;
    IF a.id IS NULL OR b IS NULL OR e.id IS NULL OR c.id IS NULL OR tc.id IS NULL OR t.id IS NULL OR i.id IS NULL
        OR d.id IS NULL OR action.id IS NULL OR NOT EXISTS (SELECT 1 FROM platform_runtime.outbox WHERE event_id=e.id)
        OR b->>'mechanism' IS DISTINCT FROM 'notification' OR b->>'node_id' IS DISTINCT FROM t.node_id
        OR b->'service_identity'->>'resource_id' IS DISTINCT FROM NEW.service_id::text
        OR e.event_type<>'task.completed' OR e.source<>'human' OR e.error_code IS NOT NULL
        OR e.occurred_at<=a.created_at OR e.trace_id<>NEW.trace_id OR e.aggregate_id<>t.id
        OR e.instance_id IS DISTINCT FROM i.id OR e.command_id IS DISTINCT FROM c.id
        OR e.business_id<>a.business_id OR e.version_id<>a.version_id OR e.actor_id IS DISTINCT FROM c.actor_id
        OR e.trace_id<>c.trace_id OR e.revision<>NEW.terminal_revision OR e.node_id IS DISTINCT FROM t.node_id
        OR c.kind<>'task' OR c.state<>'succeeded' OR c.target_id<>t.id
        OR c.business_id<>a.business_id OR c.version_id<>a.version_id
        OR tc.task_id<>t.id OR tc.instance_id<>i.id
        OR tc.payload->>'event_type' IS DISTINCT FROM 'task.completed'
        OR tc.payload->>'engine_action' IS DISTINCT FROM 'complete'
        OR tc.payload->'after'->>'state' IS DISTINCT FROM 'completed'
        OR tc.payload->'before'->>'id' IS DISTINCT FROM t.id::text OR tc.payload->'after'->>'id' IS DISTINCT FROM t.id::text
        OR tc.payload->'before'->>'instance_id' IS DISTINCT FROM i.id::text OR tc.payload->'after'->>'instance_id' IS DISTINCT FROM i.id::text
        OR tc.payload->'before'->>'node_id' IS DISTINCT FROM t.node_id OR tc.payload->'after'->>'node_id' IS DISTINCT FROM t.node_id
        OR e.outcome IS DISTINCT FROM tc.payload->>'outcome'
        OR t.state<>'completed' OR t.pending_command_id IS NOT NULL OR t.instance_id<>i.id
        OR t.revision<>NEW.terminal_revision OR t.revision IS DISTINCT FROM ((tc.payload->'before'->>'revision')::integer+2)
        OR i.business_id<>a.business_id OR i.version_id<>a.version_id OR i.deployment_id<>a.deployment_id
        OR i.definition_id<>d.definition_id OR i.process_instance_id IS NULL
        OR action.event_type<>'task.action_executed' OR action.command_id IS DISTINCT FROM c.id
        OR ROW(action.aggregate_id,action.instance_id,action.business_id,action.version_id,action.actor_id,action.trace_id,action.revision,action.node_id,action.outcome,action.occurred_at,action.source)
            IS DISTINCT FROM ROW(e.aggregate_id,e.instance_id,e.business_id,e.version_id,e.actor_id,e.trace_id,e.revision,e.node_id,e.outcome,e.occurred_at,e.source)
        OR NEW.payload->>'business_id' IS DISTINCT FROM a.business_id::text
        OR NEW.payload->>'version_id' IS DISTINCT FROM a.version_id::text
        OR NEW.payload->>'deployment_id' IS DISTINCT FROM a.deployment_id::text THEN
        RAISE EXCEPTION 'notification occurrence source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_plugins.notification_intent_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o record; a record; b jsonb; recipient text; expected uuid; BEGIN
    SELECT * INTO o FROM platform_plugins.runtime_occurrence WHERE id=NEW.occurrence_id;
    SELECT * INTO a FROM platform_plugins.runtime_activation WHERE id=o.activation_id;
    SELECT x->'binding' INTO b FROM jsonb_array_elements(a.payload->'bindings') x WHERE x->'binding'->>'id'=o.binding_id::text;
    SELECT p->>'value' INTO recipient FROM jsonb_array_elements(b->'parameters') p WHERE p->>'name'='recipient';
    IF recipient='applicant' THEN SELECT applicant_id INTO expected FROM platform_runtime.instances WHERE id=o.instance_id;
    ELSIF recipient='completing_actor' THEN SELECT actor_id INTO expected FROM platform_runtime.commands WHERE id=o.command_id;
    END IF;
    IF o.id IS NULL OR b IS NULL OR expected IS NULL OR expected<>NEW.recipient_id
        OR b->'channel'->>'resource_id' IS DISTINCT FROM NEW.channel_id::text
        OR b->'channel'->>'version' IS DISTINCT FROM NEW.channel_version::text
        OR NEW.payload->>'instance_id' IS DISTINCT FROM o.instance_id::text
        OR NEW.payload->>'task_id' IS DISTINCT FROM o.task_id::text OR NEW.created_at<>o.created_at THEN
        RAISE EXCEPTION 'notification intent source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_plugins.runtime_outbox_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a record; o record; BEGIN
    SELECT * INTO a FROM platform_plugins.runtime_activation WHERE id=NEW.activation_id;
    SELECT * INTO o FROM platform_plugins.runtime_occurrence WHERE id=NEW.occurrence_id;
    IF (NEW.operation='activated' AND (a.id IS NULL OR ROW(NEW.actor_id,NEW.trace_id,NEW.occurred_at) IS DISTINCT FROM ROW(a.actor_id,a.trace_id,a.created_at)))
        OR (NEW.operation='intent_recorded' AND (o.id IS NULL OR o.activation_id<>a.id
            OR ROW(NEW.actor_id,NEW.trace_id,NEW.occurred_at) IS DISTINCT FROM ROW(o.service_id,o.trace_id,o.created_at))) THEN
        RAISE EXCEPTION 'notification outbox source conflict' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_plugins.notification_atomic() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME='runtime_activation' THEN
        IF NOT EXISTS (SELECT 1 FROM platform_plugins.runtime_outbox WHERE activation_id=NEW.id AND operation='activated') THEN
            RAISE EXCEPTION 'notification activation event required' USING ERRCODE='23514';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM platform_plugins.notification_intent WHERE occurrence_id=NEW.id)
        OR NOT EXISTS (SELECT 1 FROM platform_plugins.runtime_outbox WHERE occurrence_id=NEW.id AND operation='intent_recorded') THEN
        RAISE EXCEPTION 'notification intent and event required' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER activation_source BEFORE INSERT ON platform_plugins.runtime_activation FOR EACH ROW EXECUTE FUNCTION platform_plugins.runtime_activation_source();
CREATE TRIGGER occurrence_source BEFORE INSERT ON platform_plugins.runtime_occurrence FOR EACH ROW EXECUTE FUNCTION platform_plugins.runtime_occurrence_source();
CREATE TRIGGER intent_source BEFORE INSERT ON platform_plugins.notification_intent FOR EACH ROW EXECUTE FUNCTION platform_plugins.notification_intent_source();
CREATE TRIGGER runtime_event_source BEFORE INSERT ON platform_plugins.runtime_outbox FOR EACH ROW EXECUTE FUNCTION platform_plugins.runtime_outbox_source();
CREATE CONSTRAINT TRIGGER activation_atomic AFTER INSERT ON platform_plugins.runtime_activation DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.notification_atomic();
CREATE CONSTRAINT TRIGGER occurrence_atomic AFTER INSERT ON platform_plugins.runtime_occurrence DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.notification_atomic();
CREATE TRIGGER activation_immutable BEFORE UPDATE OR DELETE ON platform_plugins.runtime_activation FOR EACH ROW EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER occurrence_immutable BEFORE UPDATE OR DELETE ON platform_plugins.runtime_occurrence FOR EACH ROW EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER intent_immutable BEFORE UPDATE OR DELETE ON platform_plugins.notification_intent FOR EACH ROW EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER runtime_outbox_immutable BEFORE UPDATE OR DELETE ON platform_plugins.runtime_outbox FOR EACH ROW EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER activation_no_truncate BEFORE TRUNCATE ON platform_plugins.runtime_activation FOR EACH STATEMENT EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER occurrence_no_truncate BEFORE TRUNCATE ON platform_plugins.runtime_occurrence FOR EACH STATEMENT EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER intent_no_truncate BEFORE TRUNCATE ON platform_plugins.notification_intent FOR EACH STATEMENT EXECUTE FUNCTION platform_plugins.immutable();
CREATE TRIGGER runtime_outbox_no_truncate BEFORE TRUNCATE ON platform_plugins.runtime_outbox FOR EACH STATEMENT EXECUTE FUNCTION platform_plugins.immutable();
