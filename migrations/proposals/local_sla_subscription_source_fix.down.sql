DO $$ BEGIN IF EXISTS(SELECT 1 FROM platform_plugins.sla_activation) THEN RAISE EXCEPTION 'retained_sla_activation'; END IF; END $$;
CREATE OR REPLACE FUNCTION platform_plugins.sla_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE k text; v jsonb; a record; o record; t record; i record; e record; p record; d record; b jsonb;
BEGIN
 IF TG_TABLE_NAME NOT IN ('sla_subscription','sla_outbox') THEN
  FOR k,v IN SELECT * FROM jsonb_each(to_jsonb(NEW)-'payload'-'canonical') LOOP
   IF k IN ('created_at','due') THEN
    IF ((NEW.payload->>k)::timestamptz=(v#>>'{}')::timestamptz) IS NOT TRUE THEN RAISE EXCEPTION 'sla_projection_mismatch'; END IF;
   ELSIF (NEW.payload->k=v) IS NOT TRUE THEN RAISE EXCEPTION 'sla_projection_mismatch'; END IF;
  END LOOP;
 END IF;
 IF TG_TABLE_NAME='sla_activation' THEN
  SELECT * INTO d FROM platform_runtime.deployments WHERE id=NEW.deployment_id;
  IF d.id IS NULL OR d.definition_id IS NULL OR d.engine_deployment_id IS NULL
   OR (NEW.payload->>'business_id'=d.business_id::text AND NEW.payload->>'version_id'=d.version_id::text
    AND NEW.payload->>'snapshot_hash'=d.snapshot_hash AND NEW.payload->>'profile'='local-human-task-sla.v1'
    AND jsonb_array_length(NEW.payload->'bindings') BETWEEN 1 AND 50) IS NOT TRUE
   THEN RAISE EXCEPTION 'sla_activation_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='sla_control' THEN
  SELECT * INTO a FROM platform_plugins.sla_activation WHERE id=NEW.activation_id;
  SELECT * INTO p FROM platform_plugins.sla_control WHERE activation_id=NEW.activation_id ORDER BY revision DESC LIMIT 1;
  IF (p.id IS NULL AND (NEW.revision<>1 OR NOT NEW.enabled OR NEW.actor_id<>a.actor_id
    OR NEW.idempotency_key<>a.idempotency_key OR NEW.trace_id<>a.trace_id OR NEW.created_at<>a.created_at))
   OR (p.id IS NOT NULL AND (NEW.revision<>p.revision+1 OR NEW.enabled=p.enabled OR NEW.created_at<p.created_at))
   THEN RAISE EXCEPTION 'sla_control_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='sla_occurrence' THEN
  SELECT * INTO a FROM platform_plugins.sla_activation WHERE id=NEW.activation_id;
  SELECT * INTO e FROM platform_runtime.events WHERE id=NEW.source_event_id;
  SELECT * INTO t FROM platform_runtime.human_tasks WHERE id=NEW.task_id;
  SELECT * INTO i FROM platform_runtime.instances WHERE id=NEW.instance_id;
  SELECT value INTO b FROM jsonb_array_elements(a.payload->'bindings') WHERE value->'binding'->>'id'=NEW.binding_id::text;
  IF b IS NULL OR e.id IS NULL OR t.id IS NULL OR i.id IS NULL OR e.event_type<>'task.created'
   OR e.source<>'engine' OR e.command_id IS NOT NULL OR e.trace_id<>NEW.trace_id
   OR e.business_id<>i.business_id OR e.version_id<>i.version_id
   OR e.aggregate_id<>t.id OR e.instance_id<>i.id OR t.instance_id<>i.id OR i.deployment_id<>a.deployment_id
   OR e.occurred_at<=a.created_at OR e.occurred_at<>t.created_at OR e.node_id<>t.node_id
   OR NEW.due<=e.occurred_at OR (NEW.payload->>'started_at')::timestamptz<>e.occurred_at
   OR NEW.payload->>'node_id'<>t.node_id OR b->'binding'->>'node_id'<>t.node_id
   OR b->'binding'->'service_identity'->>'resource_id'<>NEW.service_id::text
   THEN RAISE EXCEPTION 'sla_occurrence_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='sla_timer_state' THEN
  SELECT * INTO p FROM platform_plugins.sla_timer_state WHERE occurrence_id=NEW.occurrence_id ORDER BY revision DESC LIMIT 1;
  IF p.id IS NULL THEN
   IF NEW.revision<>1 OR NEW.phase<>'queued' THEN RAISE EXCEPTION 'sla_initial_state_required'; END IF;
  ELSE
   IF NEW.revision<>p.revision+1 OR NEW.created_at<p.created_at OR p.phase IN ('fired','suppressed','failed')
    OR NOT ((p.phase='queued' AND NEW.phase IN ('deploying','suppressed'))
     OR (p.phase='deploying' AND NEW.phase IN ('deployed','queued','failed','suppressed'))
     OR (p.phase='deployed' AND NEW.phase IN ('starting','suppressed'))
     OR (p.phase='starting' AND NEW.phase IN ('waiting','deployed','failed','suppressed'))
     OR (p.phase='waiting' AND NEW.phase IN ('fired','suppressed')))
    THEN RAISE EXCEPTION 'sla_state_transition_invalid'; END IF;
   FOREACH k IN ARRAY ARRAY['deployment_id','definition_id','instance_id'] LOOP
    IF p.payload->>k IS NOT NULL AND (NEW.payload->k=p.payload->k) IS NOT TRUE THEN RAISE EXCEPTION 'sla_engine_identity_changed'; END IF;
   END LOOP;
  END IF;
  IF NEW.phase IN ('deployed','starting','waiting','fired') AND (NEW.payload->>'definition_id' IS NULL OR NEW.payload->>'deployment_id' IS NULL)
   OR NEW.phase IN ('waiting','fired') AND NEW.payload->>'instance_id' IS NULL
   OR NEW.phase='fired' AND (NEW.payload->>'activity_id' IS NULL OR NEW.payload->>'fired_at' IS NULL)
   THEN RAISE EXCEPTION 'sla_engine_evidence_required'; END IF;
 ELSIF TG_TABLE_NAME='sla_notice' THEN
  SELECT * INTO o FROM platform_plugins.sla_occurrence WHERE id=NEW.occurrence_id;
  SELECT * INTO a FROM platform_plugins.sla_activation WHERE id=o.activation_id;
  SELECT * INTO p FROM platform_plugins.sla_timer_state WHERE id=NEW.timer_state_id;
  SELECT * INTO i FROM platform_runtime.instances WHERE id=o.instance_id;
  SELECT value INTO b FROM jsonb_array_elements(a.payload->'bindings') WHERE value->'binding'->>'id'=o.binding_id::text;
  IF b IS NULL OR p.occurrence_id<>o.id OR p.phase<>'fired' OR NEW.recipient_id<>i.applicant_id
   OR (p.payload->>'fired_at')::timestamptz<o.due OR NEW.created_at<(p.payload->>'fired_at')::timestamptz
   OR b->'binding'->'channel'->>'resource_id'<>NEW.channel_id::text
   OR b->'binding'->'channel'->>'version'<>NEW.channel_version::text
   THEN RAISE EXCEPTION 'sla_notice_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='sla_read' THEN
  SELECT * INTO o FROM platform_plugins.sla_notice WHERE id=NEW.notice_id;
  IF o.recipient_id<>NEW.actor_id OR o.state<>'queued' OR NEW.created_at<o.created_at
   THEN RAISE EXCEPTION 'sla_read_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='sla_subscription' THEN
  SELECT * INTO a FROM platform_plugins.sla_activation WHERE id=NEW.activation_id;
  SELECT * INTO p FROM platform_delivery.subscriptions WHERE id=NEW.subscription_id;
  IF NOT EXISTS(SELECT 1 FROM jsonb_array_elements(a.payload->'bindings') b WHERE b->'binding'->'service_identity'->>'resource_id'=NEW.service_id::text)
   OR (p.payload->>'consumer'='local-sla:'||NEW.activation_id::text||':'||NEW.service_id::text
    AND p.payload->>'stream'='workflow' AND p.payload->>'start_policy'='future_only'
    AND p.payload->>'actor_id'=a.actor_id::text AND p.payload->>'trace_id'=a.trace_id::text) IS NOT TRUE
   THEN RAISE EXCEPTION 'sla_subscription_source_mismatch'; END IF;
 ELSE
  EXECUTE format('SELECT id FROM platform_plugins.%I WHERE id=$1 AND created_at=$2',NEW.kind) INTO k USING NEW.id,NEW.occurred_at;
  IF k IS NULL THEN RAISE EXCEPTION 'sla_outbox_source_mismatch'; END IF;
 END IF;
 RETURN NEW;
END $$;
