-- UNREGISTERED F1–F3 proposal. No startup applies this file; requires reviewed 0079 proposal.
CREATE SCHEMA platform_content_provider;
CREATE FUNCTION platform_content_provider.immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'retained content provider evidence'; END $$;
CREATE FUNCTION platform_content_provider.exact_ref(v jsonb) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce(jsonb_typeof(v)='object'
 AND v - ARRAY['id','revision','sha256']='{}'::jsonb AND v ?& ARRAY['id','revision','sha256']
 AND v->>'id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
 AND jsonb_typeof(v->'revision')='number' AND v->>'revision' ~ '^[1-9][0-9]*$'
 AND v->>'sha256' ~ '^[0-9a-f]{64}$',false) $$;
CREATE TABLE platform_content_provider.policy (
 id uuid NOT NULL, revision integer NOT NULL CHECK(revision>0),
 owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
 generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 PRIMARY KEY(id,revision),
 CHECK((payload->>'id')::uuid IS NOT DISTINCT FROM id
   AND (payload->>'revision')::integer IS NOT DISTINCT FROM revision
   AND (payload->>'owner_id')::uuid IS NOT DISTINCT FROM owner_id
   AND (payload->>'generation_id')::uuid IS NOT DISTINCT FROM generation_id
   AND payload->>'purpose' IN ('document_embedding','query_embedding')
   AND platform_content_provider.exact_ref(payload->'approval'))
);
CREATE TABLE platform_content_provider.admission (
 id uuid PRIMARY KEY, policy_id uuid NOT NULL, policy_revision integer NOT NULL,
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
 generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
 context_digest text NOT NULL UNIQUE CHECK(context_digest ~ '^[0-9a-f]{64}$'),
 engine_instance uuid NOT NULL, engine_model_handle text NOT NULL,
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 FOREIGN KEY(policy_id,policy_revision) REFERENCES platform_content_provider.policy(id,revision)
   ON DELETE RESTRICT,
 UNIQUE(policy_id,policy_revision), UNIQUE(engine_instance,engine_model_handle),
 CHECK((payload->>'id')::uuid IS NOT DISTINCT FROM id
   AND (payload#>>'{context,actor_id}')::uuid IS NOT DISTINCT FROM actor_id
   AND (payload#>>'{context,generation_id}')::uuid IS NOT DISTINCT FROM generation_id
   AND (payload->>'engine_instance')::uuid IS NOT DISTINCT FROM engine_instance
   AND payload->>'engine_model_handle' IS NOT DISTINCT FROM engine_model_handle)
);
CREATE UNIQUE INDEX exact_workload ON platform_content_provider.admission
 (actor_id,generation_id,(payload#>>'{context,purpose}'),
  (coalesce(payload#>>'{context,command_id}','')),
  (coalesce(payload#>>'{context,target_id}','')),
  (coalesce(payload#>>'{context,attempt_id}','')),(coalesce(payload#>>'{context,fence}','')));
CREATE TABLE platform_content_provider.lease (
 id uuid PRIMARY KEY, admission_id uuid NOT NULL UNIQUE
   REFERENCES platform_content_provider.admission(id) ON DELETE RESTRICT,
 token_digest text NOT NULL UNIQUE CHECK(token_digest ~ '^[0-9a-f]{64}$'),
 issued_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(expires_at>issued_at AND expires_at<=issued_at+interval '300 seconds')
);
CREATE TABLE platform_content_provider.revocation (
 lease_id uuid PRIMARY KEY REFERENCES platform_content_provider.lease(id) ON DELETE RESTRICT,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE platform_content_provider.reservation (
 id uuid PRIMARY KEY, lease_id uuid NOT NULL REFERENCES platform_content_provider.lease(id)
   ON DELETE RESTRICT,
 admission_id uuid NOT NULL REFERENCES platform_content_provider.admission(id) ON DELETE RESTRICT,
 request_digest text NOT NULL CHECK(request_digest ~ '^[0-9a-f]{64}$'),
 envelope_digest text NOT NULL CHECK(envelope_digest ~ '^[0-9a-f]{64}$'),
 ordinal integer NOT NULL CHECK(ordinal BETWEEN 1 AND 100),
 max_tokens bigint NOT NULL CHECK(max_tokens BETWEEN 1 AND 1000000000000),
 max_cost_minor bigint NOT NULL CHECK(max_cost_minor BETWEEN 1 AND 1000000000000),
 input_bytes bigint NOT NULL CHECK(input_bytes BETWEEN 1 AND 32768), trace_id uuid NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 UNIQUE(lease_id,request_digest), UNIQUE(lease_id,envelope_digest), UNIQUE(admission_id,ordinal)
);
CREATE TABLE platform_content_provider.dispatch (
 reservation_id uuid PRIMARY KEY REFERENCES platform_content_provider.reservation(id) ON DELETE RESTRICT,
 trace_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT
);
CREATE TABLE platform_content_provider.completion (
 reservation_id uuid PRIMARY KEY REFERENCES platform_content_provider.reservation(id) ON DELETE RESTRICT,
 disposition text NOT NULL CHECK(disposition IN ('succeeded','rejected','unknown','cancelled')),
 response_digest text CHECK(response_digest ~ '^[0-9a-f]{64}$'), usage jsonb, response bytea,
 trace_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK((disposition IN ('succeeded','rejected')) = (usage IS NOT NULL AND response_digest IS NOT NULL)),
 CHECK((disposition='succeeded') = (response IS NOT NULL)),
 CHECK(response IS NULL OR (octet_length(response)<=4194304
   AND encode(sha256(response),'hex')=response_digest)),
 CHECK(disposition NOT IN ('unknown','cancelled') OR (usage IS NULL AND response_digest IS NULL))
);
CREATE TABLE platform_content_provider.reconciliation (
 reservation_id uuid PRIMARY KEY REFERENCES platform_content_provider.completion(reservation_id)
   ON DELETE RESTRICT,
 response_digest text NOT NULL CHECK(response_digest ~ '^[0-9a-f]{64}$'),
 usage jsonb NOT NULL CHECK(jsonb_typeof(usage)='object'), trace_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT
);

CREATE FUNCTION platform_content_provider.guard_policy() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; g platform_content.configured_generation; k text;
BEGIN
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
 IF NOT (p ?& ARRAY['id','revision','approval','owner_id','asset_id','generation_id','purpose',
   'max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens',
   'rate_numerator','rate_denominator','currency','issued_at','expires_at'])
   OR p->>'purpose' IS NULL OR p->>'currency' IS NULL
   OR p->>'issued_at' IS NULL OR p->>'expires_at' IS NULL
   OR p - ARRAY['id','revision','approval','owner_id','asset_id','generation_id','purpose',
   'max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens',
   'rate_numerator','rate_denominator','currency','issued_at','expires_at'] <> '{}'::jsonb
   OR (p->>'asset_id')::uuid IS DISTINCT FROM g.asset_id
   OR (p->>'issued_at')::timestamptz > clock_timestamp()
   OR (p->>'expires_at')::timestamptz <= clock_timestamp()
   OR (p->>'expires_at')::timestamptz > (p->>'issued_at')::timestamptz+interval '24 hours'
   OR p->>'currency' !~ '^[A-Z]{3}$'
 THEN RAISE EXCEPTION 'content provider policy scope'; END IF;
 FOREACH k IN ARRAY ARRAY['max_requests','max_input_bytes','max_tokens','max_cost_minor',
   'request_max_tokens','rate_numerator','rate_denominator'] LOOP
   IF jsonb_typeof(p->k) IS DISTINCT FROM 'number' OR p->>k !~ '^[1-9][0-9]*$'
     OR (p->>k)::numeric>1000000000000 THEN RAISE EXCEPTION 'content provider finite budget'; END IF;
 END LOOP;
 IF (p->>'max_requests')::bigint>100 OR (p->>'request_max_tokens')::bigint>(p->>'max_tokens')::bigint
 THEN RAISE EXCEPTION 'content provider finite budget'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_policy BEFORE INSERT ON platform_content_provider.policy
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_policy();

CREATE FUNCTION platform_content_provider.guard_admission() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; c jsonb:=p->'context'; b jsonb; g platform_content.configured_generation;
 a platform_content.asset; j platform_content.processing_journal; q platform_content.live_command;
 s jsonb; e jsonb; k text; source_files jsonb;
BEGIN
 SELECT payload INTO STRICT b FROM platform_content_provider.policy
   WHERE id=NEW.policy_id AND revision=NEW.policy_revision FOR UPDATE;
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
 SELECT * INTO STRICT a FROM platform_content.asset WHERE id=g.asset_id;
 IF NOT (p ?& ARRAY['id','profile','context','policy','model','provider','upstream_model','endpoint',
   'allowed_addresses','dimensions','credential','credential_generation','model_qualification',
   'source_manifest','sources','classification','engine_egress','provider_egress','engine_artifact',
   'network_proof','engine_binding','engine_instance','engine_model_handle','envelopes',
   'issued_at','expires_at','deadline_seconds'])
   OR p->>'issued_at' IS NULL OR p->>'expires_at' IS NULL OR p->>'classification' IS NULL
   OR p->>'credential_generation' IS NULL
   OR p - ARRAY['id','profile','context','policy','model','provider','upstream_model','endpoint',
   'allowed_addresses','dimensions','credential','credential_generation','model_qualification',
   'source_manifest','sources','classification','engine_egress','provider_egress','engine_artifact',
   'network_proof','engine_binding','engine_instance','engine_model_handle','envelopes',
   'issued_at','expires_at','deadline_seconds'] <> '{}'::jsonb
   OR p->>'profile' IS DISTINCT FROM 'content-embedding-broker/1' OR p->'policy' IS DISTINCT FROM b
   OR jsonb_typeof(c) IS DISTINCT FROM 'object'
   OR NOT(c ?& ARRAY['actor_id','asset_id','source_revision','generation_id','source_digest',
     'configuration_digest','purpose','command_id','target_id','state_revision','attempt_id','fence'])
   OR c - ARRAY['actor_id','asset_id','source_revision','generation_id','source_digest',
     'configuration_digest','purpose','command_id','target_id','state_revision','attempt_id','fence'] <> '{}'::jsonb
   OR c->>'purpose' IS DISTINCT FROM b->>'purpose'
   OR c->>'actor_id' IS DISTINCT FROM b->>'owner_id'
   OR (c->>'asset_id')::uuid IS DISTINCT FROM g.asset_id
   OR (c->>'source_revision')::integer IS DISTINCT FROM g.source_revision
   OR c->>'source_digest' IS DISTINCT FROM g.source_digest
   OR c->>'configuration_digest' IS DISTINCT FROM g.configuration_digest
   OR a.disabled OR a.environment<>'TEST' OR a.revision<>g.source_revision
   OR (p->>'issued_at')::timestamptz < (b->>'issued_at')::timestamptz
   OR (p->>'issued_at')::timestamptz > clock_timestamp()
   OR (p->>'expires_at')::timestamptz <= clock_timestamp()
   OR (p->>'expires_at')::timestamptz > (b->>'expires_at')::timestamptz
   OR p->>'engine_model_handle' !~ '^[A-Za-z0-9._-]{1,128}$'
   OR p->>'provider' IS NULL OR p->>'upstream_model' IS NULL OR p->>'endpoint' IS NULL
   OR p->>'endpoint' !~ '^https://[^/@?#[:space:]]+(/[^?#[:space:]]*)?/embeddings$'
   OR jsonb_typeof(p->'allowed_addresses') IS DISTINCT FROM 'array'
   OR jsonb_array_length(p->'allowed_addresses') NOT BETWEEN 1 AND 16
   OR p->>'classification' NOT IN ('Public','Internal','Sensitive','Restricted')
   OR jsonb_typeof(p->'dimensions') IS DISTINCT FROM 'number'
   OR p->>'dimensions' !~ '^[1-9][0-9]*$' OR (p->>'dimensions')::integer>65536
   OR jsonb_typeof(p->'deadline_seconds') IS DISTINCT FROM 'number'
   OR p->>'deadline_seconds' !~ '^[1-9][0-9]*$' OR (p->>'deadline_seconds')::integer>30
 THEN RAISE EXCEPTION 'content provider admission scope'; END IF;
 FOREACH k IN ARRAY ARRAY['model','credential','model_qualification','source_manifest','engine_egress',
   'provider_egress','engine_artifact','network_proof','engine_binding'] LOOP
   IF NOT platform_content_provider.exact_ref(p->k) THEN RAISE EXCEPTION 'content provider proof'; END IF;
 END LOOP;
 IF (SELECT count(DISTINCT p->refs.ref_key->>'id') FROM unnest(ARRAY['credential','model_qualification',
   'source_manifest','engine_egress','provider_egress','engine_artifact','network_proof','engine_binding']) AS refs(ref_key))<>8
 THEN RAISE EXCEPTION 'content provider independent proofs'; END IF;
 SELECT jsonb_agg(jsonb_build_object('id',file_id,'sha256',sha256) ORDER BY position)
   INTO source_files FROM platform_content.source WHERE asset_id=g.asset_id AND revision=g.source_revision;
 IF p->'sources' IS DISTINCT FROM source_files
   OR EXISTS(SELECT 1 FROM platform_content.source x JOIN platform_content.file f ON f.id=x.file_id
     WHERE x.asset_id=g.asset_id AND x.revision=g.source_revision AND (f.disabled OR f.environment<>'TEST'))
 THEN RAISE EXCEPTION 'content provider source files'; END IF;
 IF c->>'purpose'='document_embedding' THEN
   SELECT * INTO STRICT j FROM platform_content.processing_journal
     WHERE intent_id=(c->>'target_id')::uuid AND state_revision=(c->>'state_revision')::integer;
   IF c->>'command_id' IS NOT NULL OR j.state->>'state'<>'dispatching'
     OR j.state->>'lease_until' IS NULL
     OR (j.state->>'lease_until')::timestamptz<=clock_timestamp()
     OR (p->>'expires_at')::timestamptz>(j.state->>'lease_until')::timestamptz
     OR j.state->>'attempt_id' IS DISTINCT FROM c->>'attempt_id'
     OR j.state->>'fence' IS DISTINCT FROM c->>'fence'
     OR (j.state->>'cancel_requested')::boolean
     OR (j.state->>'source_revision')::integer IS DISTINCT FROM g.source_revision
     OR (j.state->>'asset_id')::uuid IS DISTINCT FROM g.asset_id
     OR NOT EXISTS(SELECT 1 FROM platform_content.processing_target
       WHERE id=j.intent_id AND configured_generation_id=g.id)
   THEN RAISE EXCEPTION 'content provider document parent'; END IF;
 ELSE
   SELECT * INTO STRICT q FROM platform_content.live_command WHERE id=(c->>'command_id')::uuid;
   IF c->>'target_id' IS NOT NULL OR c->>'state_revision' IS NOT NULL
     OR c->>'attempt_id' IS NOT NULL OR c->>'fence' IS NOT NULL
     OR q.operation<>'retrieve' OR q.actor_id<>NEW.actor_id OR q.generation_id<>NEW.generation_id
     OR q.asset_id<>g.asset_id OR EXISTS(SELECT 1 FROM platform_content.live_command_claim
       WHERE command_id=q.id)
   THEN RAISE EXCEPTION 'content provider query parent'; END IF;
 END IF;
 IF jsonb_typeof(p->'envelopes') IS DISTINCT FROM 'array'
   OR jsonb_array_length(p->'envelopes') NOT BETWEEN 1 AND 100
   OR (SELECT count(DISTINCT v->>'digest') FROM jsonb_array_elements(p->'envelopes') v)
      <>jsonb_array_length(p->'envelopes')
 THEN RAISE EXCEPTION 'content provider envelopes'; END IF;
 FOR e IN SELECT value FROM jsonb_array_elements(p->'envelopes') LOOP
   IF jsonb_typeof(e) IS DISTINCT FROM 'object'
     OR NOT (e ?& ARRAY['digest','input_bytes','items','max_tokens'])
     OR e - ARRAY['digest','input_bytes','items','max_tokens'] <> '{}'::jsonb
     OR e->>'digest' IS NULL OR jsonb_typeof(e->'input_bytes') IS DISTINCT FROM 'number'
     OR jsonb_typeof(e->'items') IS DISTINCT FROM 'number'
     OR jsonb_typeof(e->'max_tokens') IS DISTINCT FROM 'number'
     OR e->>'input_bytes' !~ '^[1-9][0-9]*$' OR e->>'items' !~ '^[1-9][0-9]*$'
     OR e->>'max_tokens' !~ '^[1-9][0-9]*$'
     OR e->>'digest' !~ '^[0-9a-f]{64}$' OR (e->>'input_bytes')::bigint NOT BETWEEN 1 AND 32768
     OR (e->>'items')::bigint NOT BETWEEN 1 AND 16 OR (e->>'max_tokens')::bigint<1
     OR (e->>'max_tokens')::bigint>(b->>'request_max_tokens')::bigint
     OR (c->>'purpose'='query_embedding' AND (jsonb_array_length(p->'envelopes')<>1
       OR (e->>'items')::integer<>1 OR (e->>'input_bytes')::integer>2000))
   THEN RAISE EXCEPTION 'content provider envelope bounds'; END IF;
 END LOOP;
 IF c->>'purpose'='query_embedding' AND ((p#>>'{envelopes,0,input_bytes}')::integer
     IS DISTINCT FROM octet_length(convert_to(q.payload#>>'{body,query}','UTF8'))
   OR p#>>'{envelopes,0,digest}' IS DISTINCT FROM encode(sha256(convert_to(
      '[' || to_jsonb(q.payload#>>'{body,query}')::text || ']','UTF8')),'hex'))
 THEN RAISE EXCEPTION 'content provider exact query envelope'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_admission BEFORE INSERT ON platform_content_provider.admission
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_admission();

CREATE FUNCTION platform_content_provider.current_parent(a platform_content_provider.admission,
  require_claim boolean DEFAULT false) RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE c jsonb:=a.payload->'context'; s jsonb; parent_until timestamptz;
BEGIN
 IF NOT EXISTS(SELECT 1 FROM platform_content.asset x WHERE x.id=(c->>'asset_id')::uuid
   AND x.environment='TEST' AND NOT x.disabled AND x.revision=(c->>'source_revision')::integer)
   OR EXISTS(SELECT 1 FROM platform_content.source x JOIN platform_content.file f ON f.id=x.file_id
     WHERE x.asset_id=(c->>'asset_id')::uuid AND x.revision=(c->>'source_revision')::integer
       AND (f.disabled OR f.environment<>'TEST')) THEN RETURN false; END IF;
 IF c->>'purpose'='document_embedding' THEN
   SELECT (state->>'lease_until')::timestamptz INTO parent_until
     FROM platform_content.processing_journal WHERE intent_id=(c->>'target_id')::uuid
       AND state_revision=(c->>'state_revision')::integer;
   IF parent_until IS NULL OR parent_until<=clock_timestamp() THEN RETURN false; END IF;
   SELECT state INTO s FROM platform_content.processing_journal
     WHERE intent_id=(c->>'target_id')::uuid ORDER BY state_revision DESC LIMIT 1;
   RETURN coalesce(s->>'attempt_id'=c->>'attempt_id' AND s->>'fence'=c->>'fence'
     AND NOT (s->>'cancel_requested')::boolean
     AND s->>'state' IN ('dispatching','pending_verification'),false);
 END IF;
 RETURN NOT EXISTS(SELECT 1 FROM platform_content.live_command_result
     WHERE command_id=(c->>'command_id')::uuid)
   AND (NOT require_claim OR EXISTS(SELECT 1 FROM platform_content.live_command_claim
     WHERE command_id=(c->>'command_id')::uuid));
END $$;

CREATE FUNCTION platform_content_provider.guard_lease() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a platform_content_provider.admission;
BEGIN
 SELECT * INTO STRICT a FROM platform_content_provider.admission WHERE id=NEW.admission_id FOR UPDATE;
 IF NEW.issued_at>clock_timestamp() OR NEW.issued_at<(a.payload->>'issued_at')::timestamptz
   OR NEW.expires_at<=clock_timestamp() OR NEW.expires_at>(a.payload->>'expires_at')::timestamptz
 THEN RAISE EXCEPTION 'content provider lease lifetime'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_lease BEFORE INSERT ON platform_content_provider.lease
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_lease();

CREATE FUNCTION platform_content_provider.guard_reservation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a platform_content_provider.admission; l platform_content_provider.lease; p jsonb; e jsonb;
 n bigint; t numeric; m numeric; b numeric;
BEGIN
 SELECT * INTO STRICT a FROM platform_content_provider.admission WHERE id=NEW.admission_id FOR UPDATE;
 SELECT * INTO STRICT l FROM platform_content_provider.lease WHERE id=NEW.lease_id;
 p:=a.payload->'policy';
 SELECT value INTO STRICT e FROM jsonb_array_elements(a.payload->'envelopes')
   WHERE value->>'digest'=NEW.envelope_digest;
 SELECT count(*) INTO n FROM platform_content_provider.reservation WHERE admission_id=a.id;
 SELECT coalesce(sum(r.max_tokens),0),coalesce(sum(r.max_cost_minor),0),coalesce(sum(r.input_bytes),0)
   INTO t,m,b FROM platform_content_provider.reservation r
   WHERE r.admission_id=a.id AND NOT EXISTS(SELECT 1 FROM platform_content_provider.completion c
     WHERE c.reservation_id=r.id AND c.disposition='cancelled');
 IF NOT platform_content_provider.current_parent(a)
   OR l.admission_id<>a.id OR l.expires_at<=clock_timestamp()
   OR (a.payload->>'expires_at')::timestamptz<=clock_timestamp()
   OR EXISTS(SELECT 1 FROM platform_content_provider.revocation WHERE lease_id=l.id)
   OR NEW.max_tokens IS DISTINCT FROM (e->>'max_tokens')::bigint
   OR NEW.input_bytes IS DISTINCT FROM (e->>'input_bytes')::bigint
   OR NEW.max_cost_minor IS DISTINCT FROM ceil(NEW.max_tokens::numeric*(p->>'rate_numerator')::numeric
     /(p->>'rate_denominator')::numeric)::bigint
   OR EXISTS(SELECT 1 FROM platform_content_provider.reservation r
     JOIN platform_content_provider.completion c ON c.reservation_id=r.id
     WHERE r.admission_id=a.id AND ((c.usage->>'total_tokens')::numeric>r.max_tokens
       OR (c.usage->>'cost_minor')::numeric>r.max_cost_minor))
   OR EXISTS(SELECT 1 FROM platform_content_provider.reservation r
     JOIN platform_content_provider.reconciliation c ON c.reservation_id=r.id
     WHERE r.admission_id=a.id AND ((c.usage->>'total_tokens')::numeric>r.max_tokens
       OR (c.usage->>'cost_minor')::numeric>r.max_cost_minor))
   OR NEW.ordinal<>n+1 OR n+1>(p->>'max_requests')::bigint
   OR t+NEW.max_tokens>(p->>'max_tokens')::numeric OR m+NEW.max_cost_minor>(p->>'max_cost_minor')::numeric
   OR b+NEW.input_bytes>(p->>'max_input_bytes')::numeric
 THEN RAISE EXCEPTION 'content provider reservation budget'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_reservation BEFORE INSERT ON platform_content_provider.reservation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_reservation();

CREATE FUNCTION platform_content_provider.guard_dispatch() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r platform_content_provider.reservation; l platform_content_provider.lease;
 a platform_content_provider.admission;
BEGIN
 SELECT * INTO STRICT r FROM platform_content_provider.reservation WHERE id=NEW.reservation_id;
 SELECT * INTO STRICT a FROM platform_content_provider.admission WHERE id=r.admission_id FOR UPDATE;
 SELECT * INTO STRICT l FROM platform_content_provider.lease WHERE id=r.lease_id;
 IF NOT platform_content_provider.current_parent(a,true)
   OR l.expires_at<=clock_timestamp() OR (a.payload->>'expires_at')::timestamptz<=clock_timestamp()
   OR EXISTS(SELECT 1 FROM platform_content_provider.revocation WHERE lease_id=l.id)
   OR EXISTS(SELECT 1 FROM platform_content_provider.completion WHERE reservation_id=r.id)
 THEN RAISE EXCEPTION 'content provider dispatch closed'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_dispatch BEFORE INSERT ON platform_content_provider.dispatch
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_dispatch();

CREATE FUNCTION platform_content_provider.guard_close() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE aid uuid; r platform_content_provider.reservation; p jsonb; u jsonb;
 a platform_content_provider.admission;
BEGIN
 IF TG_TABLE_NAME='revocation' THEN
   SELECT admission_id INTO STRICT aid FROM platform_content_provider.lease WHERE id=NEW.lease_id;
 ELSE
   SELECT * INTO STRICT r FROM platform_content_provider.reservation WHERE id=NEW.reservation_id;
   aid:=r.admission_id;
 END IF;
 SELECT * INTO STRICT a FROM platform_content_provider.admission WHERE id=aid FOR UPDATE;
 p:=a.payload->'policy';
 IF TG_TABLE_NAME='revocation' THEN RETURN NEW; END IF;
 IF TG_TABLE_NAME='completion' THEN
   IF (NEW.disposition='cancelled') = EXISTS(SELECT 1 FROM platform_content_provider.dispatch
       WHERE reservation_id=r.id)
   THEN RAISE EXCEPTION 'content provider completion claim'; END IF;
   u:=NEW.usage;
   IF NEW.disposition='succeeded' AND (NOT platform_content_provider.current_parent(a,true)
       OR EXISTS(SELECT 1 FROM platform_content_provider.revocation WHERE lease_id=r.lease_id)
       OR EXISTS(SELECT 1 FROM platform_content_provider.lease WHERE id=r.lease_id
         AND expires_at<=clock_timestamp()) OR (a.payload->>'expires_at')::timestamptz<=clock_timestamp())
     THEN RAISE EXCEPTION 'content provider revoked output'; END IF;
 ELSE
   IF NOT EXISTS(SELECT 1 FROM platform_content_provider.completion
       WHERE reservation_id=r.id AND disposition='unknown')
   THEN RAISE EXCEPTION 'content provider reconciliation requires unknown'; END IF;
   u:=NEW.usage;
 END IF;
 IF u IS NOT NULL AND (jsonb_typeof(u) IS DISTINCT FROM 'object'
   OR u - ARRAY['input_tokens','total_tokens','cost_minor','provider_request_id'] <> '{}'::jsonb
   OR NOT (u ?& ARRAY['input_tokens','total_tokens','cost_minor'])
   OR jsonb_typeof(u->'input_tokens') IS DISTINCT FROM 'number'
   OR u->>'input_tokens' !~ '^(0|[1-9][0-9]*)$'
   OR u->>'input_tokens' IS DISTINCT FROM u->>'total_tokens'
   OR (u->>'cost_minor')::numeric IS DISTINCT FROM ceil((u->>'total_tokens')::numeric
     *(p->>'rate_numerator')::numeric/(p->>'rate_denominator')::numeric))
 THEN RAISE EXCEPTION 'content provider usage evidence'; END IF;
 IF TG_TABLE_NAME='completion' THEN
   IF NEW.disposition='succeeded' AND ((u->>'total_tokens')::numeric>r.max_tokens
     OR (u->>'cost_minor')::numeric>r.max_cost_minor)
   THEN RAISE EXCEPTION 'content provider usage exceeds reservation'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_revocation BEFORE INSERT ON platform_content_provider.revocation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_close();
CREATE TRIGGER guard_completion BEFORE INSERT ON platform_content_provider.completion
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_close();
CREATE TRIGGER guard_reconciliation BEFORE INSERT ON platform_content_provider.reconciliation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.guard_close();
DO $$ DECLARE name text; BEGIN
 FOREACH name IN ARRAY ARRAY['policy','admission','lease','revocation','reservation','dispatch',
   'completion','reconciliation'] LOOP
   EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_content_provider.%I '
     'FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable()',name);
 END LOOP;
END $$;
