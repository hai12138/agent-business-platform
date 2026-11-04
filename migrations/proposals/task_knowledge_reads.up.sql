-- Approved ordered local-system L04: retain explicit source reads without changing task facts.
CREATE TABLE platform_runtime.knowledge_reads (
  id uuid PRIMARY KEY,
  task_id uuid NOT NULL REFERENCES platform_runtime.human_tasks(id) ON DELETE RESTRICT,
  actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
  idempotency_key uuid NOT NULL,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
  event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
  UNIQUE (task_id,actor_id,idempotency_key),
  CHECK ((payload->>'id')::uuid=id AND (payload->>'actor_id')::uuid=actor_id
    AND (payload->>'idempotency_key')::uuid=idempotency_key
    AND (payload->'configuration'->>'task_id')::uuid=task_id),
  CHECK (payload ?& ARRAY['id','actor_id','idempotency_key','configuration','sources',
    'configuration_digest','source_digest','created_at','trace_id']),
  CHECK (jsonb_typeof(payload->'sources')='array'
    AND jsonb_array_length(payload->'sources') BETWEEN 1 AND 100),
  CHECK (octet_length(payload::text) <= 2097152)
);
CREATE FUNCTION platform_runtime.knowledge_read_source_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM platform_runtime.human_tasks t
    JOIN platform_runtime.instances i ON i.id=t.instance_id
    WHERE t.id=NEW.task_id
      AND t.revision=(NEW.payload->'configuration'->>'task_revision')::integer
      AND t.node_id=NEW.payload->'configuration'->>'node_id'
      AND i.id=(NEW.payload->'configuration'->>'instance_id')::uuid
      AND i.business_id=(NEW.payload->'configuration'->>'business_id')::uuid
      AND i.version_id=(NEW.payload->'configuration'->>'business_version_id')::uuid
  ) THEN RAISE EXCEPTION 'knowledge_read_source_mismatch'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER knowledge_read_source_guard BEFORE INSERT ON platform_runtime.knowledge_reads
  FOR EACH ROW EXECUTE FUNCTION platform_runtime.knowledge_read_source_guard();
CREATE TRIGGER immutable_knowledge_reads BEFORE UPDATE OR DELETE
  ON platform_runtime.knowledge_reads
  FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
