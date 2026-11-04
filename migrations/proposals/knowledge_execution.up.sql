-- Approved current-local completion L04; separate from retained one-shot F/G/H journals.
CREATE SCHEMA platform_knowledge_execution;

CREATE TABLE platform_knowledge_execution.budget (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
    generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id),
    idempotency_key uuid NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    UNIQUE (owner_id,idempotency_key),
    CHECK (payload ?& ARRAY['id','owner_id','generation_id','idempotency_key','kind','audience',
      'configuration_digest','model','limit','created_at','expires_at','trace_id']),
    CHECK (payload->'limit' ?& ARRAY['max_requests','max_input_bytes','max_tokens',
      'max_cost_minor','request_max_tokens']),
    CHECK (payload->'model' ?& ARRAY['owner_id','rate_numerator','rate_denominator','currency']),
    CHECK ((payload->'limit'->>'max_requests')::bigint BETWEEN 1 AND 1000),
    CHECK ((payload->'limit'->>'max_input_bytes')::bigint BETWEEN 1 AND 20971520),
    CHECK ((payload->'limit'->>'max_tokens')::bigint BETWEEN 1 AND 1000000000000),
    CHECK ((payload->'limit'->>'max_cost_minor')::bigint BETWEEN 1 AND 1000000000000),
    CHECK ((payload->'limit'->>'request_max_tokens')::bigint BETWEEN 1
      AND (payload->'limit'->>'max_tokens')::bigint),
    CHECK ((payload->'model'->>'rate_numerator')::bigint BETWEEN 1 AND 1000000000000),
    CHECK ((payload->'model'->>'rate_denominator')::bigint BETWEEN 1 AND 1000000000000),
    CHECK (payload->>'id' IS NOT NULL AND (payload->>'id')::uuid=id),
    CHECK (payload->>'owner_id' IS NOT NULL AND (payload->>'owner_id')::uuid=owner_id),
    CHECK (payload->>'generation_id' IS NOT NULL
      AND (payload->>'generation_id')::uuid=generation_id),
    CHECK ((payload->>'idempotency_key')::uuid IS NOT DISTINCT FROM idempotency_key),
    CHECK (payload->>'kind' IN ('process','retrieve')),
    CHECK (payload->>'audience' IN ('owner','authorized_knowledge_readers')),
    CHECK (payload->>'kind'='retrieve' OR payload->>'audience'='owner'),
    CHECK ((payload->'model'->>'owner_id')::uuid IS NOT DISTINCT FROM owner_id),
    CHECK ((payload->>'expires_at')::timestamptz > (payload->>'created_at')::timestamptz)
);
CREATE TRIGGER immutable_budget BEFORE UPDATE OR DELETE ON platform_knowledge_execution.budget
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_knowledge_execution.command (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
    asset_id uuid NOT NULL,
    generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id),
    budget_id uuid NOT NULL REFERENCES platform_knowledge_execution.budget(id),
    engine_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    status text NOT NULL CHECK (status IN
      ('queued','running','waiting_engine','unknown','completed','failed')),
    revision integer NOT NULL CHECK (revision > 0),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    UNIQUE (actor_id,asset_id,idempotency_key),
    CHECK (payload ?& ARRAY['id','actor_id','asset_id','generation_id','source_revision',
      'source_digest','configuration_digest','kind','budget_id','engine_id','idempotency_key']),
    CHECK ((payload->>'kind'='process' AND payload->>'query' IS NULL
      AND payload->>'publication_id' IS NULL) OR (payload->>'kind'='retrieve'
      AND length(btrim(payload->>'query')) BETWEEN 1 AND 500
      AND (payload->>'publication_id')::uuid IS NOT NULL)),
    CHECK ((payload->>'id')::uuid IS NOT DISTINCT FROM id),
    CHECK ((payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id),
    CHECK ((payload->>'asset_id')::uuid IS NOT DISTINCT FROM asset_id),
    CHECK ((payload->>'generation_id')::uuid IS NOT DISTINCT FROM generation_id),
    CHECK ((payload->>'budget_id')::uuid IS NOT DISTINCT FROM budget_id),
    CHECK ((payload->>'engine_id')::uuid IS NOT DISTINCT FROM engine_id),
    CHECK ((payload->>'idempotency_key')::uuid IS NOT DISTINCT FROM idempotency_key)
);
CREATE UNIQUE INDEX one_active_engine_workload ON platform_knowledge_execution.command(engine_id)
WHERE status IN ('running','waiting_engine','unknown');

CREATE TABLE platform_knowledge_execution.state (
    command_id uuid NOT NULL REFERENCES platform_knowledge_execution.command(id),
    revision integer NOT NULL CHECK (revision>0),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    PRIMARY KEY(command_id,revision),
    CHECK ((payload->>'command_id')::uuid IS NOT DISTINCT FROM command_id),
    CHECK ((payload->>'revision')::integer IS NOT DISTINCT FROM revision)
);
CREATE TRIGGER immutable_state BEFORE UPDATE OR DELETE ON platform_knowledge_execution.state
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_knowledge_execution.dispatch (
    id uuid PRIMARY KEY,
    command_id uuid NOT NULL REFERENCES platform_knowledge_execution.command(id),
    step text NOT NULL CHECK (step ~ '^[a-zA-Z0-9_.:-]{1,160}$'),
    kind text NOT NULL CHECK (kind IN ('engine','embedding')),
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    request_body bytea NOT NULL CHECK (octet_length(request_body)<=3145728),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    UNIQUE(command_id,step),
    UNIQUE(command_id,kind,request_digest),
    CHECK (payload ?& ARRAY['id','command_id','step','kind','request_digest','input_bytes',
      'max_tokens','max_cost_minor','created_at']),
    CHECK (encode(sha256(request_body),'hex')=request_digest),
    CHECK ((payload->>'id')::uuid IS NOT DISTINCT FROM id),
    CHECK ((payload->>'command_id')::uuid IS NOT DISTINCT FROM command_id),
    CHECK (payload->>'step' IS NOT DISTINCT FROM step),
    CHECK (payload->>'kind' IS NOT DISTINCT FROM kind),
    CHECK (payload->>'request_digest' IS NOT DISTINCT FROM request_digest),
    CHECK ((payload->>'input_bytes')::bigint BETWEEN 0 AND 32768),
    CHECK ((payload->>'max_tokens')::bigint BETWEEN 0 AND 1000000000000),
    CHECK ((payload->>'max_cost_minor')::bigint BETWEEN 0 AND 1000000000000),
    CHECK ((kind='engine' AND (payload->>'input_bytes')::bigint=0
      AND (payload->>'max_tokens')::bigint=0 AND (payload->>'max_cost_minor')::bigint=0)
      OR (kind='embedding' AND (payload->>'input_bytes')::bigint>0
      AND (payload->>'max_tokens')::bigint>0 AND (payload->>'max_cost_minor')::bigint>0))
);
CREATE TRIGGER immutable_dispatch BEFORE UPDATE OR DELETE ON platform_knowledge_execution.dispatch
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_knowledge_execution.claim (
    dispatch_id uuid PRIMARY KEY REFERENCES platform_knowledge_execution.dispatch(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id)
);
CREATE TRIGGER immutable_claim BEFORE UPDATE OR DELETE ON platform_knowledge_execution.claim
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

CREATE TABLE platform_knowledge_execution.result (
    dispatch_id uuid PRIMARY KEY REFERENCES platform_knowledge_execution.dispatch(id),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object'),
    response_body bytea CHECK (octet_length(response_body)<=8388608),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    CHECK ((payload->>'dispatch_id')::uuid IS NOT DISTINCT FROM dispatch_id),
    CHECK (payload->>'disposition' IN ('succeeded','acknowledged','unknown','cancelled','failed')),
    CHECK ((payload->>'disposition' IN ('succeeded','acknowledged'))=(response_body IS NOT NULL)),
    CHECK (payload->>'response_sha256' IS NOT DISTINCT FROM
      CASE WHEN response_body IS NULL THEN NULL ELSE encode(sha256(response_body),'hex') END),
    CHECK ((payload->>'actual_tokens' IS NULL)=(payload->>'actual_cost_minor' IS NULL)),
    CHECK (payload->>'disposition' IN ('succeeded','acknowledged')
      OR payload->>'actual_tokens' IS NULL),
    CHECK ((payload->>'actual_tokens')::numeric BETWEEN 0 AND 1000000000000),
    CHECK ((payload->>'actual_cost_minor')::numeric BETWEEN 0 AND 1000000000000000000000000)
);
CREATE TRIGGER immutable_result BEFORE UPDATE OR DELETE ON platform_knowledge_execution.result
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();

-- Exact installed model (including credential owner/generation) and ordered request share one
-- possible supplier dispatch across workloads. This is not a cross-owner vector cache.
CREATE TABLE platform_knowledge_execution.embedding_origin (
    engine_id uuid NOT NULL,
    model jsonb NOT NULL,
    model_digest text NOT NULL CHECK (model_digest ~ '^[0-9a-f]{64}$'),
    request_digest text NOT NULL,
    dispatch_id uuid NOT NULL UNIQUE REFERENCES platform_knowledge_execution.dispatch(id),
    PRIMARY KEY(engine_id,model_digest,request_digest)
);
CREATE TRIGGER immutable_embedding_origin BEFORE UPDATE OR DELETE
ON platform_knowledge_execution.embedding_origin
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE FUNCTION platform_knowledge_execution.embedding_origin_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  NEW.model_digest := encode(sha256(convert_to(NEW.model::text,'UTF8')),'hex');
  IF NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.dispatch d
    JOIN platform_knowledge_execution.command c ON c.id=d.command_id
    JOIN platform_knowledge_execution.budget b ON b.id=c.budget_id
    WHERE d.id=NEW.dispatch_id AND d.kind='embedding' AND c.engine_id=NEW.engine_id
      AND b.payload->'model'=NEW.model AND d.request_digest=NEW.request_digest)
  THEN RAISE EXCEPTION 'knowledge_embedding_origin_mismatch'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_embedding_origin BEFORE INSERT ON platform_knowledge_execution.embedding_origin
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.embedding_origin_guard();
CREATE FUNCTION platform_knowledge_execution.retain_embedding_origin() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  INSERT INTO platform_knowledge_execution.embedding_origin(engine_id,model,request_digest,dispatch_id)
  SELECT c.engine_id,b.payload->'model',NEW.request_digest,NEW.id
  FROM platform_knowledge_execution.command c
  JOIN platform_knowledge_execution.budget b ON b.id=c.budget_id WHERE c.id=NEW.command_id;
  RETURN NEW;
END $$;
CREATE TRIGGER retain_embedding_origin AFTER INSERT ON platform_knowledge_execution.dispatch
FOR EACH ROW WHEN (NEW.kind='embedding')
EXECUTE FUNCTION platform_knowledge_execution.retain_embedding_origin();

CREATE TABLE platform_knowledge_execution.embedding_reuse (
    command_id uuid NOT NULL REFERENCES platform_knowledge_execution.command(id),
    dispatch_id uuid NOT NULL REFERENCES platform_knowledge_execution.dispatch(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    PRIMARY KEY(command_id,dispatch_id)
);
CREATE TRIGGER immutable_embedding_reuse BEFORE UPDATE OR DELETE
ON platform_knowledge_execution.embedding_reuse
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE FUNCTION platform_knowledge_execution.embedding_reuse_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.command current
    JOIN platform_knowledge_execution.budget cb ON cb.id=current.budget_id
    JOIN platform_knowledge_execution.dispatch d ON d.id=NEW.dispatch_id
    JOIN platform_knowledge_execution.command origin ON origin.id=d.command_id
    JOIN platform_knowledge_execution.budget ob ON ob.id=origin.budget_id
    JOIN platform_knowledge_execution.result r ON r.dispatch_id=d.id
    WHERE current.id=NEW.command_id AND current.id<>origin.id
      AND current.status IN ('running','waiting_engine') AND current.engine_id=origin.engine_id
      AND cb.payload->'model'=ob.payload->'model'
      AND clock_timestamp()<(cb.payload->>'expires_at')::timestamptz
      AND d.kind='embedding' AND r.payload->>'disposition'='succeeded')
  THEN RAISE EXCEPTION 'knowledge_embedding_reuse_unavailable'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_embedding_reuse BEFORE INSERT ON platform_knowledge_execution.embedding_reuse
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.embedding_reuse_guard();

CREATE TABLE platform_knowledge_execution.engine_recovery (
    dispatch_id uuid PRIMARY KEY REFERENCES platform_knowledge_execution.dispatch(id),
    observation bytea NOT NULL CHECK (octet_length(observation) BETWEEN 1 AND 1048576),
    observation_sha256 text GENERATED ALWAYS AS (encode(sha256(observation),'hex')) STORED,
    recovered_response bytea NOT NULL CHECK (octet_length(recovered_response) BETWEEN 1 AND 1048576),
    recovered_sha256 text GENERATED ALWAYS AS (encode(sha256(recovered_response),'hex')) STORED,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id)
);
CREATE TRIGGER immutable_engine_recovery BEFORE UPDATE OR DELETE
ON platform_knowledge_execution.engine_recovery
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE FUNCTION platform_knowledge_execution.engine_recovery_guard() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.dispatch d
    JOIN platform_knowledge_execution.claim cl ON cl.dispatch_id=d.id
    JOIN platform_knowledge_execution.command c ON c.id=d.command_id
    LEFT JOIN platform_knowledge_execution.result r ON r.dispatch_id=d.id
    WHERE d.id=NEW.dispatch_id AND d.kind='engine'
      AND c.status IN ('running','waiting_engine','unknown')
      AND (r.dispatch_id IS NULL OR r.payload->>'disposition'='unknown'))
  THEN RAISE EXCEPTION 'knowledge_engine_recovery_unavailable'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_engine_recovery BEFORE INSERT ON platform_knowledge_execution.engine_recovery
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.engine_recovery_guard();

CREATE TABLE platform_knowledge_execution.publication (
    id uuid PRIMARY KEY,
    asset_id uuid NOT NULL,
    source_revision integer NOT NULL CHECK (source_revision>0),
    generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id),
    command_id uuid NOT NULL REFERENCES platform_knowledge_execution.command(id),
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
    idempotency_key uuid NOT NULL,
    payload jsonb NOT NULL,
    report jsonb NOT NULL,
    coverage jsonb NOT NULL CHECK (jsonb_typeof(coverage)='array'),
    event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
    UNIQUE(asset_id,source_revision),
    UNIQUE(asset_id,actor_id,idempotency_key),
    CHECK (payload ?& ARRAY['id','asset_id','source_revision','generation_id','command_id',
      'actor_id','trace_id','idempotency_key','report_digest','request_digest','coverage','created_at']),
    CHECK ((payload->>'id')::uuid IS NOT DISTINCT FROM id),
    CHECK ((payload->>'asset_id')::uuid IS NOT DISTINCT FROM asset_id),
    CHECK ((payload->>'source_revision')::integer IS NOT DISTINCT FROM source_revision),
    CHECK ((payload->>'generation_id')::uuid IS NOT DISTINCT FROM generation_id),
    CHECK ((payload->>'command_id')::uuid IS NOT DISTINCT FROM command_id),
    CHECK ((payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id),
    CHECK ((payload->>'idempotency_key')::uuid IS NOT DISTINCT FROM idempotency_key),
    CHECK (payload->>'report_digest' ~ '^[0-9a-f]{64}$'),
    CHECK (jsonb_typeof(payload->'coverage')='array')
);
CREATE TRIGGER immutable_publication BEFORE UPDATE OR DELETE ON platform_knowledge_execution.publication
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE FUNCTION platform_knowledge_execution.publication_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE descriptions jsonb;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.command c
    JOIN platform_knowledge_execution.state s ON s.command_id=c.id AND s.revision=c.revision
    WHERE c.id=NEW.command_id AND c.status='completed' AND c.payload->>'kind'='process'
      AND c.asset_id=NEW.asset_id AND c.generation_id=NEW.generation_id
      AND (c.payload->>'source_revision')::integer=NEW.source_revision
      AND s.payload->'result'=NEW.report)
  THEN RAISE EXCEPTION 'knowledge_publication_requires_completion'; END IF;
  SELECT coalesce(jsonb_agg(value->'description' ORDER BY position),'[]'::jsonb)
    INTO descriptions FROM jsonb_array_elements(NEW.payload->'coverage') WITH ORDINALITY item(value,position);
  IF descriptions<>NEW.coverage THEN RAISE EXCEPTION 'knowledge_coverage_projection'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_publication BEFORE INSERT ON platform_knowledge_execution.publication
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.publication_guard();

CREATE FUNCTION platform_knowledge_execution.command_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE b jsonb; g platform_content.configured_generation;
BEGIN
  IF TG_OP='DELETE' THEN RAISE EXCEPTION 'knowledge_command_immutable'; END IF;
  IF TG_OP='UPDATE' THEN
    IF (to_jsonb(NEW)-'status'-'revision') IS DISTINCT FROM (to_jsonb(OLD)-'status'-'revision')
      OR NEW.revision<>OLD.revision+1 OR NOT (
        (OLD.status='queued' AND NEW.status IN ('running','failed')) OR
        (OLD.status='running' AND NEW.status IN ('waiting_engine','unknown','completed','failed')) OR
        (OLD.status='waiting_engine' AND NEW.status IN ('running','unknown','completed','failed')) OR
        (OLD.status='unknown' AND NEW.status IN ('waiting_engine','completed','failed'))
      ) THEN RAISE EXCEPTION 'knowledge_state_conflict'; END IF;
    IF (NEW.status IN ('completed','failed') OR OLD.status='unknown') AND EXISTS (
      SELECT 1 FROM platform_knowledge_execution.dispatch d
      JOIN platform_knowledge_execution.claim cl ON cl.dispatch_id=d.id
      LEFT JOIN platform_knowledge_execution.result r ON r.dispatch_id=d.id
      WHERE d.command_id=NEW.id AND (r.dispatch_id IS NULL OR r.payload->>'disposition'='unknown')
        AND NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.engine_recovery er
          WHERE er.dispatch_id=d.id)
    ) THEN RAISE EXCEPTION 'knowledge_unresolved_dispatch'; END IF;
    RETURN NEW;
  END IF;
  IF NEW.status<>'queued' OR NEW.revision<>1 THEN RAISE EXCEPTION 'knowledge_initial_state'; END IF;
  SELECT payload INTO STRICT b FROM platform_knowledge_execution.budget WHERE id=NEW.budget_id;
  SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
  IF (b->>'generation_id')::uuid<>NEW.generation_id
    OR b->>'configuration_digest'<>g.configuration_digest
    OR NEW.asset_id<>g.asset_id OR (NEW.payload->>'source_revision')::integer<>g.source_revision
    OR NEW.payload->>'source_digest'<>g.source_digest
    OR NEW.payload->>'configuration_digest'<>g.configuration_digest
    OR NEW.payload->>'kind'<>b->>'kind'
    OR ((b->>'owner_id')::uuid<>NEW.actor_id AND b->>'audience'<>'authorized_knowledge_readers')
    OR clock_timestamp()>=(b->>'expires_at')::timestamptz
  THEN RAISE EXCEPTION 'knowledge_budget_context'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_command BEFORE INSERT OR UPDATE OR DELETE
ON platform_knowledge_execution.command FOR EACH ROW
EXECUTE FUNCTION platform_knowledge_execution.command_guard();

CREATE FUNCTION platform_knowledge_execution.state_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE c platform_knowledge_execution.command;
BEGIN
  SELECT * INTO STRICT c FROM platform_knowledge_execution.command WHERE id=NEW.command_id;
  IF c.revision<>NEW.revision OR c.status IS DISTINCT FROM NEW.payload->>'status'
  THEN RAISE EXCEPTION 'knowledge_state_projection'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_state BEFORE INSERT ON platform_knowledge_execution.state
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.state_guard();
CREATE FUNCTION platform_knowledge_execution.state_required() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.state
    WHERE command_id=NEW.id AND revision=NEW.revision AND payload->>'status'=NEW.status)
  THEN RAISE EXCEPTION 'knowledge_state_required'; END IF;
  RETURN NEW;
END $$;
CREATE CONSTRAINT TRIGGER require_state AFTER INSERT OR UPDATE ON platform_knowledge_execution.command
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION platform_knowledge_execution.state_required();

CREATE FUNCTION platform_knowledge_execution.dispatch_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE c platform_knowledge_execution.command; b jsonb; u record; p jsonb:=NEW.payload;
BEGIN
  SELECT * INTO STRICT c FROM platform_knowledge_execution.command WHERE id=NEW.command_id FOR UPDATE;
  IF c.status NOT IN ('running','waiting_engine') THEN RAISE EXCEPTION 'knowledge_workload_inactive'; END IF;
  IF NEW.kind='engine' THEN RETURN NEW; END IF;
  SELECT payload INTO STRICT b FROM platform_knowledge_execution.budget WHERE id=c.budget_id FOR UPDATE;
  SELECT count(*) AS requests, coalesce(sum((d.payload->>'input_bytes')::bigint),0) AS bytes,
    coalesce(sum(coalesce((r.payload->>'actual_tokens')::numeric,
      CASE WHEN r.payload->>'disposition'='cancelled' THEN 0 ELSE (d.payload->>'max_tokens')::numeric END)),0) AS tokens,
    coalesce(sum(coalesce((r.payload->>'actual_cost_minor')::numeric,
      CASE WHEN r.payload->>'disposition'='cancelled' THEN 0 ELSE (d.payload->>'max_cost_minor')::numeric END)),0) AS cost
  INTO u FROM platform_knowledge_execution.dispatch d
  JOIN platform_knowledge_execution.command dc ON dc.id=d.command_id
  LEFT JOIN platform_knowledge_execution.result r ON r.dispatch_id=d.id
  WHERE dc.budget_id=c.budget_id AND d.kind='embedding';
  IF clock_timestamp()>=(b->>'expires_at')::timestamptz
    OR (p->>'max_tokens')::numeric>(b->'limit'->>'request_max_tokens')::numeric
    OR (p->>'max_cost_minor')::numeric<>ceil((p->>'max_tokens')::numeric
      *(b->'model'->>'rate_numerator')::numeric/(b->'model'->>'rate_denominator')::numeric)
    OR u.requests+1>(b->'limit'->>'max_requests')::numeric
    OR u.bytes+(p->>'input_bytes')::numeric>(b->'limit'->>'max_input_bytes')::numeric
    OR u.tokens+(p->>'max_tokens')::numeric>(b->'limit'->>'max_tokens')::numeric
    OR u.cost+(p->>'max_cost_minor')::numeric>(b->'limit'->>'max_cost_minor')::numeric
  THEN RAISE EXCEPTION 'knowledge_budget_exhausted'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_dispatch BEFORE INSERT ON platform_knowledge_execution.dispatch
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.dispatch_guard();

CREATE FUNCTION platform_knowledge_execution.result_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE d platform_knowledge_execution.dispatch; disposition text:=NEW.payload->>'disposition'; b jsonb;
BEGIN
  SELECT * INTO STRICT d FROM platform_knowledge_execution.dispatch WHERE id=NEW.dispatch_id FOR UPDATE;
  IF disposition='cancelled' THEN
    IF EXISTS(SELECT 1 FROM platform_knowledge_execution.claim WHERE dispatch_id=d.id)
    THEN RAISE EXCEPTION 'knowledge_claim_cannot_cancel'; END IF;
  ELSIF NOT EXISTS(SELECT 1 FROM platform_knowledge_execution.claim WHERE dispatch_id=d.id)
  THEN RAISE EXCEPTION 'knowledge_result_requires_claim'; END IF;
  IF d.kind='engine' AND NEW.payload->>'actual_tokens' IS NOT NULL
  THEN RAISE EXCEPTION 'knowledge_engine_usage'; END IF;
  IF d.kind='embedding' AND disposition='succeeded' AND NEW.payload->>'actual_tokens' IS NULL
  THEN RAISE EXCEPTION 'knowledge_embedding_usage_required'; END IF;
  IF d.kind='embedding' AND disposition='acknowledged'
  THEN RAISE EXCEPTION 'knowledge_embedding_not_ack'; END IF;
  SELECT bgt.payload INTO STRICT b FROM platform_knowledge_execution.budget bgt
  JOIN platform_knowledge_execution.command c ON c.budget_id=bgt.id WHERE c.id=d.command_id;
  IF NEW.payload->>'actual_tokens' IS NOT NULL AND (NEW.payload->>'actual_cost_minor')::numeric
    <>ceil((NEW.payload->>'actual_tokens')::numeric*(b->'model'->>'rate_numerator')::numeric
      /(b->'model'->>'rate_denominator')::numeric)
  THEN RAISE EXCEPTION 'knowledge_usage_cost_mismatch'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_result BEFORE INSERT ON platform_knowledge_execution.result
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.result_guard();
CREATE FUNCTION platform_knowledge_execution.claim_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE s text; k text; expiration timestamptz;
BEGIN
  PERFORM 1 FROM platform_knowledge_execution.dispatch WHERE id=NEW.dispatch_id FOR UPDATE;
  SELECT c.status,d.kind,(b.payload->>'expires_at')::timestamptz INTO STRICT s,k,expiration
  FROM platform_knowledge_execution.command c
  JOIN platform_knowledge_execution.dispatch d ON d.command_id=c.id
  JOIN platform_knowledge_execution.budget b ON b.id=c.budget_id WHERE d.id=NEW.dispatch_id;
  IF s NOT IN ('running','waiting_engine') OR EXISTS (
    SELECT 1 FROM platform_knowledge_execution.result WHERE dispatch_id=NEW.dispatch_id)
    OR (k='embedding' AND clock_timestamp()>=expiration)
  THEN RAISE EXCEPTION 'knowledge_claim_unavailable'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_claim BEFORE INSERT ON platform_knowledge_execution.claim
FOR EACH ROW EXECUTE FUNCTION platform_knowledge_execution.claim_guard();
