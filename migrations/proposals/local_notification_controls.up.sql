-- L05 adds lifecycle and in-platform read evidence to the existing 0060 journals.
CREATE TABLE platform_plugins.runtime_control (
 id uuid PRIMARY KEY,
 activation_id uuid NOT NULL REFERENCES platform_plugins.runtime_activation(id) ON DELETE RESTRICT,
 revision integer NOT NULL CHECK(revision>0), enabled boolean NOT NULL,
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
 trace_id uuid NOT NULL, idempotency_key uuid NOT NULL, request_digest text NOT NULL,
 reason text NOT NULL CHECK(length(reason) BETWEEN 1 AND 2000), created_at timestamptz NOT NULL,
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 UNIQUE(activation_id,revision), UNIQUE(actor_id,idempotency_key),
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK((payload->>'id'=id::text AND payload->>'activation_id'=activation_id::text
   AND (payload->>'revision')::integer=revision AND (payload->>'enabled')::boolean=enabled
   AND payload->>'actor_id'=actor_id::text AND payload->>'trace_id'=trace_id::text
   AND payload->>'idempotency_key'=idempotency_key::text AND payload->>'request_digest'=request_digest
   AND payload->>'reason'=reason AND (payload->>'created_at')::timestamptz=created_at
   AND payload->>'integrity_hash'=integrity_hash AND request_digest ~ '^[a-f0-9]{64}$') IS TRUE)
);
CREATE TABLE platform_plugins.runtime_subscription (
 activation_id uuid NOT NULL REFERENCES platform_plugins.runtime_activation(id) ON DELETE RESTRICT,
 service_id uuid NOT NULL REFERENCES platform_identity.service_identities(id) ON DELETE RESTRICT,
 subscription_id uuid NOT NULL UNIQUE REFERENCES platform_delivery.subscriptions(id) ON DELETE RESTRICT,
 PRIMARY KEY(activation_id,service_id)
);
CREATE TABLE platform_plugins.notification_read (
 id uuid PRIMARY KEY,
 intent_id uuid NOT NULL UNIQUE REFERENCES platform_plugins.notification_intent(id) ON DELETE RESTRICT,
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
 trace_id uuid NOT NULL, idempotency_key uuid NOT NULL, created_at timestamptz NOT NULL,
 payload jsonb NOT NULL, canonical text NOT NULL, integrity_hash text NOT NULL,
 UNIQUE(actor_id,idempotency_key),
 CHECK(canonical::jsonb=payload-'integrity_hash'),
 CHECK(integrity_hash=encode(sha256(convert_to(canonical,'UTF8')),'hex')),
 CHECK((payload->>'id'=id::text AND payload->>'intent_id'=intent_id::text
   AND payload->>'actor_id'=actor_id::text AND payload->>'trace_id'=trace_id::text
   AND payload->>'idempotency_key'=idempotency_key::text
   AND (payload->>'created_at')::timestamptz=created_at AND payload->>'integrity_hash'=integrity_hash) IS TRUE)
);
CREATE TABLE platform_plugins.control_outbox (
 sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
 id uuid PRIMARY KEY, operation text NOT NULL CHECK(operation IN ('runtime_control','notification_read')),
 actor_id uuid NOT NULL, trace_id uuid NOT NULL, occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE FUNCTION platform_plugins.control_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous_control record; a record; i record; s record;
BEGIN
 IF TG_TABLE_NAME='runtime_control' THEN
  SELECT * INTO previous_control FROM platform_plugins.runtime_control WHERE activation_id=NEW.activation_id ORDER BY revision DESC LIMIT 1;
  SELECT * INTO a FROM platform_plugins.runtime_activation WHERE id=NEW.activation_id;
  IF (previous_control.id IS NULL AND (NEW.revision<>1 OR NOT NEW.enabled OR a.actor_id<>NEW.actor_id OR a.trace_id<>NEW.trace_id
       OR a.idempotency_key<>NEW.idempotency_key OR a.request_digest<>NEW.request_digest OR a.created_at<>NEW.created_at))
     OR (previous_control.id IS NOT NULL AND (NEW.revision<>previous_control.revision+1 OR NEW.enabled=previous_control.enabled OR NEW.created_at<previous_control.created_at))
     OR a.id IS NULL THEN RAISE EXCEPTION 'notification_control_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='runtime_subscription' THEN
  SELECT * INTO a FROM platform_plugins.runtime_activation WHERE id=NEW.activation_id;
  SELECT * INTO s FROM platform_delivery.subscriptions WHERE id=NEW.subscription_id;
  IF a.id IS NULL OR s.id IS NULL OR NOT EXISTS (
   SELECT 1 FROM jsonb_array_elements(a.payload->'bindings') b
   WHERE b->'binding'->'service_identity'->>'resource_id'=NEW.service_id::text)
   OR (s.payload->>'consumer'='local-notification:'||NEW.activation_id::text||':'||NEW.service_id::text
    AND s.payload->>'stream'='workflow' AND s.payload->>'start_policy'='future_only'
    AND s.payload->>'version'='1' AND s.payload->>'actor_id'=a.actor_id::text
    AND s.payload->>'trace_id'=a.trace_id::text) IS NOT TRUE
   THEN RAISE EXCEPTION 'notification_subscription_source_mismatch'; END IF;
 ELSIF TG_TABLE_NAME='notification_read' THEN
  SELECT * INTO i FROM platform_plugins.notification_intent WHERE id=NEW.intent_id;
  IF i.id IS NULL OR i.state<>'queued' OR i.recipient_id<>NEW.actor_id OR NEW.created_at<i.created_at
   THEN RAISE EXCEPTION 'notification_read_source_mismatch'; END IF;
 ELSE
  IF NEW.operation='runtime_control' THEN
   SELECT * INTO a FROM platform_plugins.runtime_control WHERE id=NEW.id;
  ELSE
   SELECT * INTO a FROM platform_plugins.notification_read WHERE id=NEW.id;
  END IF;
  IF a.id IS NULL OR a.actor_id<>NEW.actor_id OR a.trace_id<>NEW.trace_id
   THEN RAISE EXCEPTION 'notification_control_event_mismatch'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE FUNCTION platform_plugins.control_atomic_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM platform_plugins.control_outbox WHERE id=NEW.id AND operation=TG_TABLE_NAME)
 THEN RAISE EXCEPTION 'notification_control_event_required'; END IF;
 RETURN NULL;
END $$;
DO $$ DECLARE name text; BEGIN
 FOREACH name IN ARRAY ARRAY['runtime_control','runtime_subscription','notification_read','control_outbox'] LOOP
  EXECUTE format('CREATE TRIGGER source_guard BEFORE INSERT ON platform_plugins.%I FOR EACH ROW EXECUTE FUNCTION platform_plugins.control_source_guard()',name);
  EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_plugins.%I FOR EACH ROW EXECUTE FUNCTION platform_plugins.immutable()',name);
  EXECUTE format('CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_plugins.%I FOR EACH STATEMENT EXECUTE FUNCTION platform_plugins.immutable()',name);
 END LOOP;
END $$;
CREATE CONSTRAINT TRIGGER control_atomic AFTER INSERT ON platform_plugins.runtime_control DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.control_atomic_guard();
CREATE CONSTRAINT TRIGGER read_atomic AFTER INSERT ON platform_plugins.notification_read DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.control_atomic_guard();
CREATE FUNCTION platform_plugins.activation_controls_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM platform_plugins.runtime_control WHERE activation_id=NEW.id AND revision=1)
 OR EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.payload->'bindings') b WHERE NOT EXISTS (
   SELECT 1 FROM platform_plugins.runtime_subscription s WHERE s.activation_id=NEW.id
     AND s.service_id::text=b->'binding'->'service_identity'->>'resource_id'))
 THEN RAISE EXCEPTION 'notification_activation_controls_required'; END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER activation_controls AFTER INSERT ON platform_plugins.runtime_activation DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_plugins.activation_controls_guard();
