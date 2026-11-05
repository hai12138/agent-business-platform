-- L05 current-local trigger sources; every old instance and journal remains.
CREATE TABLE platform_plugins.trigger_activation (
 id uuid PRIMARY KEY, deployment_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.deployments(id),
 applicant_id uuid NOT NULL REFERENCES platform_identity.platform_users(id), actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
 idempotency_key uuid NOT NULL, trace_id uuid NOT NULL, created_at timestamptz NOT NULL, UNIQUE(actor_id,idempotency_key),
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK(payload->>'integrity_hash'=integrity_hash)
);
CREATE TABLE platform_plugins.trigger_control (
 id uuid PRIMARY KEY, activation_id uuid NOT NULL REFERENCES platform_plugins.trigger_activation(id),
 revision integer NOT NULL CHECK(revision>0), enabled boolean NOT NULL, actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
 idempotency_key uuid NOT NULL, trace_id uuid NOT NULL, created_at timestamptz NOT NULL, UNIQUE(activation_id,revision), UNIQUE(actor_id,idempotency_key),
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK(payload->>'integrity_hash'=integrity_hash)
);
CREATE TABLE platform_plugins.trigger_occurrence (
 id uuid PRIMARY KEY, activation_id uuid NOT NULL REFERENCES platform_plugins.trigger_activation(id),
 binding_id uuid NOT NULL, kind text NOT NULL CHECK(kind IN ('event','schedule')),
 source_event_id uuid REFERENCES platform_runtime.events(id), source_instance_id uuid REFERENCES platform_runtime.instances(id),
 source_task_id uuid REFERENCES platform_runtime.human_tasks(id), due timestamptz,
 service_id uuid NOT NULL REFERENCES platform_identity.service_identities(id), trace_id uuid NOT NULL, created_at timestamptz NOT NULL,
 UNIQUE NULLS NOT DISTINCT(activation_id,binding_id,source_event_id),
 CHECK((kind='schedule' AND due IS NOT NULL AND source_event_id IS NULL AND source_instance_id IS NULL AND source_task_id IS NULL)
 OR (kind='event' AND due IS NULL AND source_event_id IS NOT NULL AND source_instance_id IS NOT NULL AND source_task_id IS NOT NULL)),
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK(payload->>'integrity_hash'=integrity_hash)
);
CREATE TABLE platform_plugins.trigger_timer_state (
 id uuid PRIMARY KEY, occurrence_id uuid NOT NULL REFERENCES platform_plugins.trigger_occurrence(id),
 revision integer NOT NULL CHECK(revision>0), phase text NOT NULL CHECK(phase IN ('queued','deploying','deployed','starting','waiting','fired','suppressed','failed')),
 created_at timestamptz NOT NULL, UNIQUE(occurrence_id,revision),
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK(payload->>'integrity_hash'=integrity_hash)
);
CREATE TABLE platform_plugins.trigger_start_link (
 id uuid PRIMARY KEY, occurrence_id uuid NOT NULL UNIQUE REFERENCES platform_plugins.trigger_occurrence(id),
 command_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.commands(id), instance_id uuid NOT NULL UNIQUE REFERENCES platform_runtime.instances(id),
 applicant_id uuid NOT NULL REFERENCES platform_identity.platform_users(id), service_id uuid NOT NULL REFERENCES platform_identity.service_identities(id), created_at timestamptz NOT NULL,
 FOREIGN KEY(command_id,occurrence_id) REFERENCES platform_runtime.command_admissions(command_id,reference_id),
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK(payload->>'integrity_hash'=integrity_hash)
);
CREATE TABLE platform_plugins.trigger_subscription (
 activation_id uuid NOT NULL REFERENCES platform_plugins.trigger_activation(id),
 service_id uuid NOT NULL REFERENCES platform_identity.service_identities(id),
 subscription_id uuid NOT NULL UNIQUE REFERENCES platform_delivery.subscriptions(id), PRIMARY KEY(activation_id,service_id)
);
CREATE TABLE platform_plugins.trigger_outbox (
 sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE, id uuid PRIMARY KEY,
 kind text NOT NULL CHECK(kind IN ('trigger_activation','trigger_control','trigger_occurrence','trigger_timer_state','trigger_start_link')),
 occurred_at timestamptz NOT NULL
);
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
        'source=ANYARRAY[''api'',''admin_test'',''conversation'']') THEN
        RAISE EXCEPTION 'unexpected Runtime source constraint' USING ERRCODE='23514';
    END IF;
    EXECUTE format('ALTER TABLE platform_runtime.instances DROP CONSTRAINT %I',names[1]);
    ALTER TABLE platform_runtime.instances ADD CONSTRAINT instances_source_check
        CHECK (source IN ('api','admin_test','conversation','event','schedule'));
END; $$;

CREATE FUNCTION platform_plugins.trigger_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE k text; v jsonb; a record; o record; t record; i record; e record; c record; p record; d record; b jsonb; fields jsonb; source_node text; source_version text; source_business text;
BEGIN
 IF TG_TABLE_NAME NOT IN ('trigger_subscription','trigger_outbox') THEN
  FOR k,v IN SELECT * FROM jsonb_each(to_jsonb(NEW)-'payload'-'canonical') LOOP
   IF k IN ('created_at','due') AND v<>'null'::jsonb THEN
    IF ((NEW.payload->>k)::timestamptz=(v#>>'{}')::timestamptz) IS NOT TRUE THEN RAISE EXCEPTION 'trigger_projection_mismatch'; END IF;
   ELSIF (NEW.payload->k=v) IS NOT TRUE THEN RAISE EXCEPTION 'trigger_projection_mismatch'; END IF;
  END LOOP;
 END IF;
 IF TG_TABLE_NAME='trigger_activation' THEN
  SELECT * INTO d FROM platform_runtime.deployments WHERE id=NEW.deployment_id;
  SELECT snapshot->'blueprint' INTO fields FROM platform_business.versions WHERE id=d.version_id;
  IF d.id IS NULL OR d.environment<>'TEST' OR d.definition_id IS NULL OR d.engine_deployment_id IS NULL
   OR (NEW.applicant_id=NEW.actor_id AND NEW.payload->>'business_id'=d.business_id::text
    AND NEW.payload->>'version_id'=d.version_id::text AND NEW.payload->>'snapshot_hash'=d.snapshot_hash
    AND NEW.payload->>'profile'='local-business-start-trigger.v1' AND jsonb_typeof(NEW.payload->'fields')='object'
    AND jsonb_array_length(NEW.payload->'bindings') BETWEEN 1 AND 50) IS NOT TRUE
   OR (SELECT jsonb_agg(x->'binding' ORDER BY n) FROM jsonb_array_elements(NEW.payload->'bindings') WITH ORDINALITY q(x,n))
     IS DISTINCT FROM (SELECT jsonb_agg(x ORDER BY n) FROM jsonb_array_elements(fields->'plugin_runtime'->'bindings') WITH ORDINALITY q(x,n) WHERE x->>'mechanism'='trigger')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.payload->'bindings') x WHERE NOT EXISTS(
    SELECT 1 FROM jsonb_array_elements(fields->'configuration'->'triggers') y WHERE y=x->'definition'))
   THEN RAISE EXCEPTION 'trigger_activation_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='trigger_control' THEN
  SELECT * INTO a FROM platform_plugins.trigger_activation WHERE id=NEW.activation_id;
  SELECT * INTO p FROM platform_plugins.trigger_control WHERE activation_id=NEW.activation_id ORDER BY revision DESC LIMIT 1;
  IF NEW.actor_id<>a.applicant_id OR (p.id IS NULL AND (NEW.revision<>1 OR NOT NEW.enabled OR NEW.idempotency_key<>a.idempotency_key OR NEW.created_at<>a.created_at))
   OR (p.id IS NOT NULL AND (NEW.revision<>p.revision+1 OR NEW.enabled=p.enabled OR NEW.created_at<p.created_at))
   THEN RAISE EXCEPTION 'trigger_control_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='trigger_occurrence' THEN
  SELECT * INTO a FROM platform_plugins.trigger_activation WHERE id=NEW.activation_id;
  SELECT value INTO b FROM jsonb_array_elements(a.payload->'bindings') WHERE value->'binding'->>'id'=NEW.binding_id::text;
  IF b IS NULL OR (b->'definition'->>'kind'=NEW.kind AND b->'binding'->'service_identity'->>'resource_id'=NEW.service_id::text) IS NOT TRUE
   THEN RAISE EXCEPTION 'trigger_binding_source_mismatch'; END IF;
  IF NEW.kind='schedule' THEN
   IF (NEW.due=(b->'definition'->>'schedule')::timestamptz AND NEW.due>a.created_at) IS NOT TRUE THEN RAISE EXCEPTION 'trigger_schedule_source_mismatch'; END IF;
  ELSE
   SELECT * INTO e FROM platform_runtime.events WHERE id=NEW.source_event_id;
   SELECT * INTO t FROM platform_runtime.human_tasks WHERE id=NEW.source_task_id;
   SELECT * INTO i FROM platform_runtime.instances WHERE id=NEW.source_instance_id;
   SELECT * INTO c FROM platform_runtime.commands WHERE id=e.command_id;
   SELECT value->>'value' INTO source_business FROM jsonb_array_elements(b->'binding'->'parameters') WHERE value->>'name'='source_business_id';
   SELECT value->>'value' INTO source_version FROM jsonb_array_elements(b->'binding'->'parameters') WHERE value->>'name'='source_version_id';
   SELECT value->>'value' INTO source_node FROM jsonb_array_elements(b->'binding'->'parameters') WHERE value->>'name'='source_node_id';
   IF (e.event_type='task.completed' AND e.source='human' AND e.aggregate_id=t.id AND e.instance_id=i.id AND t.instance_id=i.id
    AND t.state='completed' AND e.node_id=t.node_id AND c.kind='task' AND c.state='succeeded' AND c.target_id=t.id AND c.actor_id=e.actor_id
    AND i.business_id=e.business_id AND i.version_id=e.version_id AND e.occurred_at>a.created_at
    AND e.business_id::text=source_business AND e.version_id::text=source_version AND e.node_id=source_node
    AND source_version<>a.payload->>'version_id' AND e.trace_id=NEW.trace_id) IS NOT TRUE
    THEN RAISE EXCEPTION 'trigger_event_source_mismatch'; END IF;
  END IF;
 ELSIF TG_TABLE_NAME='trigger_timer_state' THEN
  SELECT * INTO o FROM platform_plugins.trigger_occurrence WHERE id=NEW.occurrence_id;
  IF o.kind<>'schedule' THEN RAISE EXCEPTION 'scheduled_trigger_required'; END IF;
  SELECT * INTO p FROM platform_plugins.trigger_timer_state WHERE occurrence_id=NEW.occurrence_id ORDER BY revision DESC LIMIT 1;
  IF p.id IS NULL THEN
   IF NEW.revision<>1 OR NEW.phase<>'queued' THEN RAISE EXCEPTION 'trigger_initial_state_required'; END IF;
  ELSE
   IF NEW.revision<>p.revision+1 OR NEW.created_at<p.created_at OR p.phase IN ('fired','suppressed','failed')
    OR NOT ((p.phase='queued' AND NEW.phase IN ('deploying','suppressed'))
     OR (p.phase='deploying' AND NEW.phase IN ('deployed','queued','failed','suppressed'))
     OR (p.phase='deployed' AND NEW.phase IN ('starting','suppressed'))
     OR (p.phase='starting' AND NEW.phase IN ('waiting','deployed','failed','suppressed'))
     OR (p.phase='waiting' AND NEW.phase IN ('fired','suppressed')))
    THEN RAISE EXCEPTION 'trigger_state_transition_invalid'; END IF;
   FOREACH k IN ARRAY ARRAY['deployment_id','definition_id','instance_id'] LOOP
    IF p.payload->>k IS NOT NULL AND (NEW.payload->k=p.payload->k) IS NOT TRUE THEN RAISE EXCEPTION 'trigger_engine_identity_changed'; END IF;
   END LOOP;
  END IF;
  IF NEW.phase IN ('deployed','starting','waiting','fired') AND (NEW.payload->>'definition_id' IS NULL OR NEW.payload->>'deployment_id' IS NULL)
   OR NEW.phase IN ('waiting','fired') AND NEW.payload->>'instance_id' IS NULL
   OR NEW.phase='fired' AND (NEW.payload->>'activity_id' IS NULL OR NEW.payload->>'fired_at' IS NULL)
   THEN RAISE EXCEPTION 'trigger_engine_evidence_required'; END IF;
 ELSIF TG_TABLE_NAME='trigger_start_link' THEN
  SELECT * INTO o FROM platform_plugins.trigger_occurrence WHERE id=NEW.occurrence_id;
  SELECT * INTO a FROM platform_plugins.trigger_activation WHERE id=o.activation_id;
  SELECT * INTO c FROM platform_runtime.commands WHERE id=NEW.command_id;
  SELECT * INTO i FROM platform_runtime.instances WHERE id=NEW.instance_id;
  IF (c.kind='start' AND c.state='pending' AND c.target_id=i.id AND c.actor_id=a.applicant_id AND c.key='trigger:'||o.id::text
   AND c.trace_id=o.trace_id AND i.applicant_id=a.applicant_id AND i.deployment_id=a.deployment_id AND i.source=o.kind
   AND i.fields=a.payload->'fields' AND NEW.applicant_id=a.applicant_id AND NEW.service_id=o.service_id) IS NOT TRUE
   OR NOT EXISTS(SELECT 1 FROM platform_runtime.command_admissions WHERE command_id=c.id AND reference_id=o.id AND authority='business_trigger')
   OR (o.kind='schedule' AND NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_timer_state WHERE occurrence_id=o.id AND phase='fired'))
   THEN RAISE EXCEPTION 'trigger_start_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='trigger_subscription' THEN
  SELECT * INTO a FROM platform_plugins.trigger_activation WHERE id=NEW.activation_id;
  SELECT * INTO p FROM platform_delivery.subscriptions WHERE id=NEW.subscription_id;
  IF NOT EXISTS(SELECT 1 FROM jsonb_array_elements(a.payload->'bindings') x WHERE x->'definition'->>'kind'='event' AND x->'binding'->'service_identity'->>'resource_id'=NEW.service_id::text)
   OR (p.payload->>'consumer'='local-trigger:'||NEW.activation_id::text||':'||NEW.service_id::text AND p.payload->>'stream'='workflow'
    AND p.payload->>'start_policy'='future_only' AND p.payload->>'actor_id'=a.actor_id::text AND p.payload->>'trace_id'=a.trace_id::text) IS NOT TRUE
   THEN RAISE EXCEPTION 'trigger_subscription_source_mismatch'; END IF;
 ELSE
  EXECUTE format('SELECT id FROM platform_plugins.%I WHERE id=$1 AND created_at=$2',NEW.kind) INTO k USING NEW.id,NEW.occurred_at;
  IF k IS NULL THEN RAISE EXCEPTION 'trigger_outbox_source_mismatch'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE FUNCTION platform_plugins.trigger_atomic_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_outbox WHERE id=NEW.id AND kind=TG_TABLE_NAME) THEN RAISE EXCEPTION 'trigger_outbox_required'; END IF;
 IF TG_TABLE_NAME='trigger_activation' AND (NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_control WHERE activation_id=NEW.id AND revision=1)
  OR EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.payload->'bindings') x WHERE
   (x->'definition'->>'kind'='schedule' AND NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_occurrence WHERE activation_id=NEW.id AND binding_id::text=x->'binding'->>'id'))
   OR (x->'definition'->>'kind'='event' AND NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_subscription WHERE activation_id=NEW.id AND service_id::text=x->'binding'->'service_identity'->>'resource_id'))))
 THEN RAISE EXCEPTION 'trigger_activation_children_required'; END IF;
 IF TG_TABLE_NAME='trigger_occurrence' AND NEW.payload->>'kind'='schedule' AND NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_timer_state WHERE occurrence_id=NEW.id AND revision=1)
 THEN RAISE EXCEPTION 'trigger_timer_required'; END IF;
 RETURN NULL;
END $$;
CREATE FUNCTION platform_plugins.trigger_runtime_association() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_TABLE_NAME='instances' THEN
  IF NEW.source IN ('event','schedule') AND NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_start_link WHERE instance_id=NEW.id)
   THEN RAISE EXCEPTION 'trigger_start_link_required'; END IF;
 ELSE
  IF NEW.authority='business_trigger' AND NOT EXISTS(SELECT 1 FROM platform_plugins.trigger_start_link WHERE command_id=NEW.command_id AND occurrence_id=NEW.reference_id)
   THEN RAISE EXCEPTION 'trigger_admission_link_required'; END IF;
 END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER trigger_start_association AFTER INSERT ON platform_runtime.instances DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.trigger_runtime_association();
CREATE CONSTRAINT TRIGGER trigger_command_association AFTER INSERT ON platform_runtime.command_admissions DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.trigger_runtime_association();
DO $$ DECLARE name text; BEGIN
 FOREACH name IN ARRAY ARRAY['trigger_activation','trigger_control','trigger_occurrence','trigger_timer_state','trigger_start_link','trigger_subscription','trigger_outbox'] LOOP
  EXECUTE format('CREATE TRIGGER source_guard BEFORE INSERT ON platform_plugins.%I FOR EACH ROW EXECUTE FUNCTION platform_plugins.trigger_source_guard()',name);
  EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_plugins.%I FOR EACH ROW EXECUTE FUNCTION platform_plugins.immutable()',name);
  EXECUTE format('CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_plugins.%I FOR EACH STATEMENT EXECUTE FUNCTION platform_plugins.immutable()',name);
  IF name NOT IN ('trigger_subscription','trigger_outbox') THEN
   EXECUTE format('CREATE CONSTRAINT TRIGGER atomic AFTER INSERT ON platform_plugins.%I DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.trigger_atomic_guard()',name);
  END IF;
 END LOOP;
END $$;
