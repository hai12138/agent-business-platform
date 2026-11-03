-- APPROVED CR-RAGFLOW-RC2-RETAINED-WINDOW-20261103 A-D. Unregistered TEST increment.
-- One additive table; historical payloads and budget allocations are never rewritten.
LOCK TABLE platform_content_provider.g_incarnation, platform_content_provider.g_binding,
 platform_content_provider.g_ceiling, platform_content_provider.admission,
 platform_content_provider.g_admission_link, platform_content.live_qualification IN ACCESS EXCLUSIVE MODE;
CREATE TABLE platform_content_provider.g_revalidation (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object'
 AND payload ?& ARRAY['id','revision','environment','actor_id','asset_id','generation_id','source_digest','configuration_digest','incarnation','binding','document_admission','completions','proofs','max_total_requests','max_total_cost_minor','currency','artifact_digests','review_digest','issued_at','expires_at']
 AND payload - ARRAY['id','revision','environment','actor_id','asset_id','generation_id','source_digest','configuration_digest','incarnation','binding','document_admission','completions','proofs','max_total_requests','max_total_cost_minor','currency','artifact_digests','review_digest','issued_at','expires_at']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE INDEX g_revalidation_scope ON platform_content_provider.g_revalidation((payload#>>'{incarnation,id}'));
CREATE TRIGGER immutable_g_revalidation BEFORE UPDATE OR DELETE ON platform_content_provider.g_revalidation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();

CREATE FUNCTION platform_content_provider.g_revalidation_proof(w jsonb, original jsonb)
RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE found jsonb; n integer;
BEGIN
 IF w IS NULL THEN RETURN original; END IF;
 SELECT count(*) INTO n FROM jsonb_array_elements(w->'proofs') p WHERE p->'original'=original;
 IF n<>1 THEN RAISE EXCEPTION 'G exact retained proof required'; END IF;
 SELECT p->'current' INTO STRICT found FROM jsonb_array_elements(w->'proofs') p WHERE p->'original'=original;
 RETURN found;
END $$;

CREATE FUNCTION platform_content_provider.g_validate_revalidation(w jsonb)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE i jsonb; b jsonb; a jsonb; c jsonb; ceiling jsonb; context jsonb; refs jsonb[];
 pair jsonb; oldproof jsonb; fresh jsonb; oldwaiver jsonb; newwaiver jsonb; enginewaiver jsonb;
 kinds text[]:=ARRAY['engine','network','model','transform','binding','tariff','source']; pos integer:=0;
 k text; completed jsonb; recorded jsonb; cost bigint; tokens bigint; n integer;
 g platform_content.configured_generation; asset platform_content.asset; link platform_content_provider.g_admission_link;
 latest jsonb; original_state jsonb;
BEGIN
 IF EXISTS(SELECT 1 FROM jsonb_each(w) x WHERE x.value='null'::jsonb)
  OR w->>'environment' IS DISTINCT FROM 'TEST'
  OR (w->>'issued_at')::timestamptz>clock_timestamp()
  OR (w->>'expires_at')::timestamptz<=clock_timestamp()
  OR (w->>'expires_at')::timestamptz<=(w->>'issued_at')::timestamptz
  OR (w->>'expires_at')::timestamptz>(w->>'issued_at')::timestamptz+interval '24 hours'
  OR w->>'source_digest' !~ '^[0-9a-f]{64}$' OR w->>'configuration_digest' !~ '^[0-9a-f]{64}$'
  OR w->>'review_digest' !~ '^[0-9a-f]{64}$' OR w->>'currency' !~ '^[A-Z]{3}$'
  OR jsonb_typeof(w->'max_total_requests') IS DISTINCT FROM 'number'
  OR w->>'max_total_requests' !~ '^[1-9][0-9]*$' OR (w->>'max_total_requests')::integer NOT BETWEEN 2 AND 100
  OR jsonb_typeof(w->'max_total_cost_minor') IS DISTINCT FROM 'number'
  OR w->>'max_total_cost_minor' !~ '^[1-9][0-9]*$' OR (w->>'max_total_cost_minor')::numeric>1000000000000
  OR jsonb_typeof(w->'artifact_digests') IS DISTINCT FROM 'array'
  OR jsonb_array_length(w->'artifact_digests') NOT BETWEEN 1 AND 20
  OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(w->'artifact_digests') v WHERE v !~ '^[0-9a-f]{64}$')
  OR (SELECT count(DISTINCT v) FROM jsonb_array_elements_text(w->'artifact_digests') v)<>jsonb_array_length(w->'artifact_digests')
  OR jsonb_typeof(w->'proofs') IS DISTINCT FROM 'array' OR jsonb_array_length(w->'proofs')<>7
  OR jsonb_typeof(w->'completions') IS DISTINCT FROM 'array' OR jsonb_array_length(w->'completions') NOT BETWEEN 1 AND 100
  OR EXISTS(SELECT 1 FROM platform_content_provider.g_revocation WHERE fact_id=(w->>'id')::uuid)
 THEN RAISE EXCEPTION 'G invalid retained window'; END IF;
 i:=platform_content_provider.g_exact('g_incarnation',w->'incarnation');
 b:=platform_content_provider.g_exact('g_binding',w->'binding');
 PERFORM 1 FROM platform_content_provider.g_incarnation WHERE id=(i->>'id')::uuid FOR UPDATE;
 IF EXISTS(SELECT 1 FROM platform_content_provider.g_revalidation r
   WHERE r.payload#>'{incarnation}'=w->'incarnation' AND r.id<>(w->>'id')::uuid
   AND (r.payload->>'expires_at')::timestamptz>clock_timestamp()
   AND NOT EXISTS(SELECT 1 FROM platform_content_provider.g_revocation x WHERE x.fact_id=r.id))
 THEN RAISE EXCEPTION 'G overlapping retained window'; END IF;
 SELECT payload INTO STRICT a FROM platform_content_provider.admission WHERE id=(w#>>'{document_admission,id}')::uuid;
 IF NOT platform_content_provider.exact_ref(w->'document_admission')
  OR w->'document_admission' IS DISTINCT FROM jsonb_build_object('id',a->'id','revision',1,'sha256',platform_content_provider.g_digest(a))
  OR a->>'profile' IS DISTINCT FROM 'content-embedding-broker/2'
  OR a#>>'{context,purpose}' IS DISTINCT FROM 'document_embedding' OR a ? 'revalidation'
  OR a->'engine_binding' IS DISTINCT FROM w->'binding' OR b->'incarnation' IS DISTINCT FROM w->'incarnation'
  OR (a->>'issued_at')::timestamptz>=(w->>'issued_at')::timestamptz
  OR a#>>'{policy,currency}' IS DISTINCT FROM w->>'currency'
 THEN RAISE EXCEPTION 'G original document admission mismatch'; END IF;
 context:=a->'context';
 FOREACH k IN ARRAY ARRAY['actor_id','asset_id','generation_id','source_digest','configuration_digest'] LOOP
  IF context->k IS DISTINCT FROM w->k THEN RAISE EXCEPTION 'G retained workload mismatch'; END IF;
 END LOOP;
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=(w->>'generation_id')::uuid;
 SELECT * INTO STRICT asset FROM platform_content.asset WHERE id=g.asset_id;
 IF asset.disabled OR asset.environment<>'TEST' OR asset.revision<>g.source_revision
  OR w->>'asset_id' IS DISTINCT FROM g.asset_id::text OR w->>'source_digest' IS DISTINCT FROM g.source_digest
  OR w->>'configuration_digest' IS DISTINCT FROM g.configuration_digest
 THEN RAISE EXCEPTION 'G retained source stale'; END IF;
 SELECT * INTO STRICT link FROM platform_content_provider.g_admission_link WHERE admission_id=(a->>'id')::uuid;
 SELECT payload INTO STRICT c FROM platform_content_provider.g_consent WHERE id=link.consent_id;
 PERFORM platform_content_provider.g_exact('g_consent',platform_content_provider.g_ref(c));
 ceiling:=platform_content_provider.g_exact('g_ceiling',c#>'{offer,ceiling}');
 IF link.binding_id<>(b->>'id')::uuid OR EXISTS(SELECT 1 FROM platform_content_provider.revocation WHERE lease_id=link.lease_id)
  OR a->'policy' IS DISTINCT FROM c->'policy'
 THEN RAISE EXCEPTION 'G retained document revoked'; END IF;
 SELECT state INTO STRICT original_state FROM platform_content.processing_journal
  WHERE intent_id=(context->>'target_id')::uuid AND state_revision=(context->>'state_revision')::integer;
 SELECT state INTO STRICT latest FROM platform_content.processing_journal
  WHERE intent_id=(context->>'target_id')::uuid ORDER BY state_revision DESC LIMIT 1;
 IF original_state->>'state' IS DISTINCT FROM 'dispatching'
  OR latest->>'state' NOT IN ('pending_verification','complete') OR (latest->>'cancel_requested')::boolean
  OR (original_state->>'cancel_requested')::boolean
 THEN RAISE EXCEPTION 'G original processing unavailable'; END IF;
 FOREACH k IN ARRAY ARRAY['generation_id','asset_id','source_revision','attempt_id','fence'] LOOP
  IF original_state->k IS DISTINCT FROM context->k OR latest->k IS DISTINCT FROM context->k
  THEN RAISE EXCEPTION 'G original processing context mismatch'; END IF;
 END LOOP;
 IF NOT EXISTS(SELECT 1 FROM platform_content.live_publication_command q
  JOIN platform_content.live_publication_claim claim ON claim.command_id=q.id
  JOIN platform_content.live_processing_admission pa ON pa.qualification_id=q.qualification_id
  JOIN platform_content.live_qualification qualification ON qualification.id=pa.qualification_id
  WHERE q.operation='process' AND q.command_key=(c#>>'{offer,command_key}')::uuid
   AND q.request_digest=c#>>'{offer,request_digest}' AND q.actor_id=(w->>'actor_id')::uuid
   AND q.generation_id=g.id AND q.asset_id=g.asset_id
   AND pa.target_id=(context->>'target_id')::uuid AND pa.state_revision=(context->>'state_revision')::integer
   AND qualification.payload#>'{material,issuer}'=platform_content_provider.g_ref(c)
   AND NOT EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation x WHERE x.qualification_id=qualification.id))
 THEN RAISE EXCEPTION 'G original processing proof unavailable'; END IF;
 SELECT count(*),coalesce(sum((result.usage->>'cost_minor')::bigint),0),coalesce(sum((result.usage->>'total_tokens')::bigint),0),
  jsonb_agg(jsonb_build_object('id',r.id,'revision',1,'sha256',platform_content_provider.g_digest(jsonb_build_object(
    'reservation_id',r.id,'disposition',result.disposition,'response_digest',result.response_digest,'usage',result.usage,'trace_id',result.trace_id))) ORDER BY r.id)
 INTO n,cost,tokens,completed
 FROM platform_content_provider.reservation r
 JOIN platform_content_provider.dispatch d ON d.reservation_id=r.id
 JOIN platform_content_provider.completion result ON result.reservation_id=r.id
 WHERE r.admission_id=(a->>'id')::uuid AND r.lease_id=link.lease_id AND result.disposition='succeeded'
  AND (result.usage->>'cost_minor')::bigint<=r.max_cost_minor AND (result.usage->>'total_tokens')::bigint<=r.max_tokens
  AND EXISTS(SELECT 1 FROM jsonb_array_elements(a->'envelopes') e WHERE e->>'digest'=r.envelope_digest
   AND (e->>'input_bytes')::bigint=r.input_bytes AND (e->>'max_tokens')::bigint>=r.max_tokens);
 SELECT jsonb_agg(v ORDER BY v->>'id') INTO recorded FROM jsonb_array_elements(w->'completions') v;
 IF n<>jsonb_array_length(a->'envelopes') OR n<>(SELECT count(*) FROM platform_content_provider.reservation WHERE admission_id=(a->>'id')::uuid)
  OR completed IS DISTINCT FROM recorded OR n+1>(w->>'max_total_requests')::integer
  OR cost>(a#>>'{policy,max_cost_minor}')::bigint OR tokens>(a#>>'{policy,max_tokens}')::bigint
  OR cost>=(w->>'max_total_cost_minor')::bigint
 THEN RAISE EXCEPTION 'G retained successful evidence incomplete'; END IF;
 refs:=ARRAY[i->'qualification',i->'network_proof',b->'model_qualification',b->'transform_qualification',b->'configuration_readback',ceiling->'tariff_qualification',ceiling->'reviewed_evidence'];
 IF (SELECT count(DISTINCT v#>>'{original,id}') FROM jsonb_array_elements(w->'proofs') v)<>7
  OR (SELECT count(DISTINCT v#>>'{current,id}') FROM jsonb_array_elements(w->'proofs') v)<>7
  OR EXISTS(SELECT 1 FROM jsonb_array_elements(w->'proofs') x JOIN jsonb_array_elements(w->'proofs') y ON x#>>'{original,id}'=y#>>'{current,id}')
 THEN RAISE EXCEPTION 'G independent revalidation proofs'; END IF;
 FOR pair IN SELECT value FROM jsonb_array_elements(w->'proofs') LOOP
  pos:=pos+1;
  IF pair - ARRAY['kind','original','current']<>'{}'::jsonb OR pair->>'kind' IS DISTINCT FROM kinds[pos]
   OR pair->'original' IS DISTINCT FROM refs[pos] THEN RAISE EXCEPTION 'G seven original proofs'; END IF;
  oldproof:=platform_content_provider.g_exact('g_qualification',pair->'original');
  fresh:=platform_content_provider.g_exact('g_qualification',pair->'current');
  IF fresh->>'kind' IS DISTINCT FROM kinds[pos] OR oldproof->>'kind' IS DISTINCT FROM kinds[pos]
   OR fresh->>'reviewer_id' IS DISTINCT FROM w->>'actor_id'
   OR (fresh->>'issued_at')::timestamptz>(w->>'issued_at')::timestamptz
   OR (fresh->>'expires_at')::timestamptz<(w->>'expires_at')::timestamptz
  THEN RAISE EXCEPTION 'G fresh proof scope'; END IF;
  FOREACH k IN ARRAY ARRAY['subject_digest','tokens_per_byte','tokens_per_item','provenance','checks'] LOOP
   IF oldproof->k IS DISTINCT FROM fresh->k THEN RAISE EXCEPTION 'G proof semantic substitution'; END IF;
  END LOOP;
  oldwaiver:=oldproof->'security_waiver'; newwaiver:=fresh->'security_waiver';
  IF (oldwaiver IS NULL) IS DISTINCT FROM (newwaiver IS NULL)
   OR oldwaiver-ARRAY['issued_at','expires_at','decision_digest'] IS DISTINCT FROM newwaiver-ARRAY['issued_at','expires_at','decision_digest']
  THEN RAISE EXCEPTION 'G security acceptance scope changed'; END IF;
  IF pos<=2 THEN
   newwaiver:=platform_content_provider.g_check_test_security(fresh);
   IF pos=1 THEN enginewaiver:=newwaiver;
   ELSIF newwaiver IS DISTINCT FROM enginewaiver THEN RAISE EXCEPTION 'G mixed retained security acceptance'; END IF;
  END IF;
 END LOOP;
END $$;

CREATE FUNCTION platform_content_provider.g_revalidation_exact(ref jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE w jsonb;
BEGIN
 w:=platform_content_provider.g_exact('g_revalidation',ref);
 PERFORM platform_content_provider.g_validate_revalidation(w);
 RETURN w;
END $$;
CREATE FUNCTION platform_content_provider.g_guard_revalidation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM platform_content_provider.g_validate_revalidation(NEW.payload); RETURN NEW; END $$;
CREATE TRIGGER guard_g_revalidation BEFORE INSERT ON platform_content_provider.g_revalidation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_revalidation();

CREATE FUNCTION platform_content_provider.g_revalidation_budget(w jsonb, admitted uuid, proposed bigint)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE spent bigint; original uuid:=(w#>>'{document_admission,id}')::uuid;
BEGIN
 PERFORM 1 FROM platform_content_provider.g_incarnation WHERE id=(w#>>'{incarnation,id}')::uuid FOR UPDATE;
 IF EXISTS(SELECT 1 FROM platform_content_provider.admission WHERE generation_id=(w->>'generation_id')::uuid
  AND id<>original AND id<>admitted) THEN RAISE EXCEPTION 'G retained query allocation exhausted'; END IF;
 SELECT coalesce(sum((c.usage->>'cost_minor')::bigint),0) INTO spent
 FROM platform_content_provider.reservation r JOIN platform_content_provider.completion c ON c.reservation_id=r.id
 WHERE r.admission_id=original AND c.disposition='succeeded';
 IF proposed<1 OR proposed+spent>(w->>'max_total_cost_minor')::bigint
 THEN RAISE EXCEPTION 'G retained aggregate budget exhausted'; END IF;
END $$;

CREATE OR REPLACE FUNCTION platform_content_provider.g_exact(tab text, ref jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE p jsonb; BEGIN
 IF tab NOT IN ('g_qualification','g_incarnation','g_binding','g_ceiling','g_consent','g_manifest','g_revalidation') OR NOT platform_content_provider.exact_ref(ref) THEN RAISE EXCEPTION 'G invalid reference'; END IF;
 EXECUTE format('SELECT payload FROM platform_content_provider.%I WHERE id=$1',tab) INTO STRICT p USING (ref->>'id')::uuid;
 IF platform_content_provider.g_ref(p) IS DISTINCT FROM ref OR EXISTS(SELECT 1 FROM platform_content_provider.g_revocation WHERE fact_id=(ref->>'id')::uuid) THEN RAISE EXCEPTION 'G stale reference'; END IF;
 RETURN p;
END $$;
ALTER TABLE platform_content_provider.g_ceiling DROP CONSTRAINT g_ceiling_check;
ALTER TABLE platform_content_provider.g_ceiling ADD CONSTRAINT g_ceiling_check CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','actor_id','asset_id','generation_id','purpose','binding','classification','bounds','rate_numerator','rate_denominator','currency','tariff_qualification','reviewed_evidence','issued_at']
 AND payload - ARRAY['id','revision','actor_id','asset_id','generation_id','purpose','binding','classification','bounds','rate_numerator','rate_denominator','currency','tariff_qualification','reviewed_evidence','issued_at','revalidation']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$');
CREATE OR REPLACE FUNCTION platform_content_provider.g_guard_link() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a jsonb; c jsonb; b jsonb; m jsonb; i jsonb; ceiling jsonb; ref jsonb; proof jsonb; w jsonb; l platform_content_provider.lease; k text;
BEGIN
 SELECT payload INTO STRICT a FROM platform_content_provider.admission WHERE id=NEW.admission_id;
 SELECT payload INTO STRICT c FROM platform_content_provider.g_consent WHERE id=NEW.consent_id;
 SELECT payload INTO STRICT b FROM platform_content_provider.g_binding WHERE id=NEW.binding_id;
 SELECT payload INTO STRICT m FROM platform_content_provider.g_manifest WHERE id=NEW.manifest_id;
 i:=platform_content_provider.g_exact('g_incarnation',b->'incarnation');
 SELECT * INTO STRICT l FROM platform_content_provider.lease WHERE id=NEW.lease_id;
 ceiling:=platform_content_provider.g_exact('g_ceiling',c#>'{offer,ceiling}');
 IF a->'revalidation' IS DISTINCT FROM ceiling->'revalidation' THEN RAISE EXCEPTION 'G exact revalidation link'; END IF;
 IF a ? 'revalidation' THEN
  w:=platform_content_provider.g_revalidation_exact(a->'revalidation');
  IF a#>>'{context,purpose}' IS DISTINCT FROM 'query_embedding' OR a->'engine_binding' IS DISTINCT FROM w->'binding'
   OR a#>>'{context,actor_id}' IS DISTINCT FROM w->>'actor_id'
   OR a#>>'{context,asset_id}' IS DISTINCT FROM w->>'asset_id'
   OR a#>>'{context,generation_id}' IS DISTINCT FROM w->>'generation_id'
   OR a#>>'{context,source_digest}' IS DISTINCT FROM w->>'source_digest'
   OR a#>>'{context,configuration_digest}' IS DISTINCT FROM w->>'configuration_digest'
   OR (a->>'issued_at')::timestamptz<(w->>'issued_at')::timestamptz
  THEN RAISE EXCEPTION 'G revalidation admission scope'; END IF;
  PERFORM platform_content_provider.g_revalidation_budget(w,NEW.admission_id,(a#>>'{policy,max_cost_minor}')::bigint);
 END IF;
 FOREACH ref IN ARRAY ARRAY[i->'qualification',i->'network_proof',b->'model_qualification',
   b->'transform_qualification',b->'configuration_readback',ceiling->'tariff_qualification',ceiling->'reviewed_evidence'] LOOP
  proof:=platform_content_provider.g_exact('g_qualification',platform_content_provider.g_revalidation_proof(w,ref));
  IF (a->>'expires_at')::timestamptz>(proof->>'expires_at')::timestamptz
  THEN RAISE EXCEPTION 'G qualification deadline'; END IF;
 END LOOP;
 IF a->>'profile' IS DISTINCT FROM 'content-embedding-broker/2' OR a->'policy' IS DISTINCT FROM c->'policy'
  OR a->'source_manifest' IS DISTINCT FROM platform_content_provider.g_ref(m)
  OR a->'engine_binding' IS DISTINCT FROM platform_content_provider.g_ref(b)
  OR a->'sources' IS DISTINCT FROM m->'sources' OR a->'envelopes' IS DISTINCT FROM m->'envelopes'
  OR a#>>'{context,generation_id}' IS DISTINCT FROM m->>'generation_id'
  OR a#>>'{context,source_digest}' IS DISTINCT FROM m->>'source_digest'
  OR a#>>'{context,configuration_digest}' IS DISTINCT FROM m->>'configuration_digest'
  OR a#>>'{context,purpose}' IS DISTINCT FROM m->>'purpose'
  OR a->'engine_artifact' IS DISTINCT FROM i->'engine_artifact' OR a->'network_proof' IS DISTINCT FROM i->'network_proof'
  OR a->>'engine_instance' IS DISTINCT FROM i->>'engine_instance'
  OR a->>'engine_model_handle' IS DISTINCT FROM 'gslot-'||replace(a->>'id','-','')
  OR l.admission_id<>NEW.admission_id OR l.expires_at>coalesce((w->>'expires_at')::timestamptz,(i->>'expires_at')::timestamptz)
  OR a->>'classification' IS DISTINCT FROM c#>>'{offer,classification}'
  OR c#>'{offer,binding}' IS DISTINCT FROM platform_content_provider.g_ref(b)
 THEN RAISE EXCEPTION 'G exact admission link'; END IF;
 FOREACH k IN ARRAY ARRAY['model','provider','upstream_model','endpoint','allowed_addresses','dimensions','credential','credential_generation','model_qualification','engine_egress','provider_egress'] LOOP
  IF a->k IS DISTINCT FROM b->k THEN RAISE EXCEPTION 'G exact binding'; END IF;
 END LOOP;
 IF a#>>'{context,purpose}'='document_embedding' THEN
 IF NOT EXISTS(
  SELECT 1 FROM platform_content.live_publication_command q
  JOIN platform_content.live_publication_claim x ON x.command_id=q.id
  WHERE q.operation='process' AND q.command_key=(c#>>'{offer,command_key}')::uuid
    AND q.request_digest=c#>>'{offer,request_digest}' AND q.actor_id=(c#>>'{offer,actor_id}')::uuid
    AND q.asset_id=(a#>>'{context,asset_id}')::uuid AND q.generation_id=(a#>>'{context,generation_id}')::uuid)
 THEN RAISE EXCEPTION 'G process consent'; END IF;
 END IF;
 IF a#>>'{context,purpose}'='query_embedding' AND NOT EXISTS(SELECT 1 FROM platform_content.live_command q WHERE q.id=(a#>>'{context,command_id}')::uuid AND q.command_key=(c#>>'{offer,command_key}')::uuid AND q.request_digest=c#>>'{offer,request_digest}' AND q.actor_id=(c#>>'{offer,actor_id}')::uuid AND q.payload#>>'{body,query}'=c#>>'{offer,query}') THEN RAISE EXCEPTION 'G command consent'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION platform_content_provider.g_guard_fact() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; parent jsonb; b jsonb; w jsonb; k text; n numeric; s numeric; e jsonb;
 g platform_content.configured_generation; f platform_content.file; src platform_content.source;
 blocks text[]; extracted bytea; segment_list jsonb; expected_mapping jsonb;
 first_end integer; body_start integer; body_end integer; mapped jsonb;
BEGIN
 IF EXISTS(SELECT 1 FROM jsonb_each(p) x WHERE x.value='null'::jsonb
   AND NOT (TG_TABLE_NAME='g_qualification' AND x.key IN ('tokens_per_byte','tokens_per_item'))
   AND NOT (TG_TABLE_NAME='g_manifest' AND x.key='query_digest'))
 THEN RAISE EXCEPTION 'G null required fact'; END IF;
 IF TG_TABLE_NAME='g_qualification' THEN
  IF (p->>'kind'='model') AND (jsonb_typeof(p->'tokens_per_byte') IS DISTINCT FROM 'number'
   OR p->>'tokens_per_byte' !~ '^[1-9][0-9]*$' OR (p->>'tokens_per_byte')::integer>100
   OR jsonb_typeof(p->'tokens_per_item') IS DISTINCT FROM 'number'
   OR p->>'tokens_per_item' !~ '^(0|[1-9][0-9]*)$' OR (p->>'tokens_per_item')::integer>10000)
  THEN RAISE EXCEPTION 'G measured token bound'; END IF;
  IF p->>'provenance' NOT IN ('operator_reviewed_measurement','operator_reviewed_pre_dispatch')
   OR p->>'kind' NOT IN ('engine','network','model','transform','tariff','binding','source')
   OR p->>'subject_digest' !~ '^[0-9a-f]{64}$' OR p->>'review_digest' !~ '^[0-9a-f]{64}$'
   OR jsonb_typeof(p->'artifact_digests') IS DISTINCT FROM 'array' OR jsonb_array_length(p->'artifact_digests') NOT BETWEEN 1 AND 20
   OR jsonb_typeof(p->'checks') IS DISTINCT FROM 'array' OR jsonb_array_length(p->'checks') NOT BETWEEN 1 AND 32
   OR (p->>'issued_at')::timestamptz>clock_timestamp() OR (p->>'expires_at')::timestamptz<=clock_timestamp()
   OR (p->>'expires_at')::timestamptz>(p->>'issued_at')::timestamptz+interval '24 hours'
  THEN RAISE EXCEPTION 'G qualification'; END IF;
 ELSIF TG_TABLE_NAME='g_incarnation' THEN
  PERFORM platform_content_provider.g_exact('g_qualification',p->'qualification');
  PERFORM platform_content_provider.g_exact('g_qualification',p->'network_proof');
  IF p->>'profile' IS DISTINCT FROM 'content-embedding-broker/2' OR p->>'token_digest' !~ '^[0-9a-f]{64}$'
   OR p->>'broker_endpoint' !~ '^https://localhost:[1-9][0-9]{0,4}/v1$'
   OR (p->>'expires_at')::timestamptz<=clock_timestamp() OR (p->>'issued_at')::timestamptz>clock_timestamp()
   OR (p->>'expires_at')::timestamptz>(p->>'issued_at')::timestamptz+interval '24 hours'
  THEN RAISE EXCEPTION 'G incarnation'; END IF;
 ELSIF TG_TABLE_NAME='g_binding' THEN
  parent:=platform_content_provider.g_exact('g_incarnation',p->'incarnation');
  FOREACH k IN ARRAY ARRAY['model_qualification','configuration_readback','transform_qualification'] LOOP PERFORM platform_content_provider.g_exact('g_qualification',p->k); END LOOP;
  IF (p->>'expires_at')::timestamptz>(parent->>'expires_at')::timestamptz
   OR (p->>'issued_at')::timestamptz>clock_timestamp() OR (p->>'expires_at')::timestamptz<=clock_timestamp()
   OR (p->>'dimensions')::integer NOT BETWEEN 1 AND 65536 OR p->>'wire_model' !~ '^[A-Za-z0-9._:/@-]{1,200}$'
  THEN RAISE EXCEPTION 'G binding'; END IF;
 ELSIF TG_TABLE_NAME='g_ceiling' THEN
  parent:=platform_content_provider.g_exact('g_binding',p->'binding');
  IF p ? 'revalidation' THEN
   w:=platform_content_provider.g_revalidation_exact(p->'revalidation');
   IF p->>'purpose' IS DISTINCT FROM 'query_embedding' OR p->'binding' IS DISTINCT FROM w->'binding'
    OR p->>'actor_id' IS DISTINCT FROM w->>'actor_id' OR p->>'asset_id' IS DISTINCT FROM w->>'asset_id'
    OR p->>'generation_id' IS DISTINCT FROM w->>'generation_id'
    OR p->>'currency' IS DISTINCT FROM w->>'currency'
    OR (p->>'issued_at')::timestamptz<(w->>'issued_at')::timestamptz
    OR p#>>'{bounds,max_requests}' IS DISTINCT FROM '1'
   THEN RAISE EXCEPTION 'G revalidation ceiling scope'; END IF;
  END IF;
  PERFORM platform_content_provider.g_exact('g_qualification',p->'reviewed_evidence');
  PERFORM platform_content_provider.g_exact('g_qualification',p->'tariff_qualification');
  IF p->>'purpose' NOT IN ('document_embedding','query_embedding')
    OR p->>'classification' NOT IN ('Public','Internal','Sensitive','Restricted')
    OR (p#>>'{bounds,expires_at}')::timestamptz>least((p->>'issued_at')::timestamptz+interval '24 hours',coalesce((w->>'expires_at')::timestamptz,(parent->>'expires_at')::timestamptz))
    OR (p->>'issued_at')::timestamptz>clock_timestamp() OR (p#>>'{bounds,expires_at}')::timestamptz<=clock_timestamp()
  THEN RAISE EXCEPTION 'G ceiling'; END IF;
  FOREACH k IN ARRAY ARRAY['max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens'] LOOP
   IF jsonb_typeof(p->'bounds'->k) IS DISTINCT FROM 'number' OR p->'bounds'->>k !~ '^[1-9][0-9]*$' OR (p->'bounds'->>k)::numeric>1000000000000 THEN RAISE EXCEPTION 'G finite ceiling'; END IF;
  END LOOP;
 ELSIF TG_TABLE_NAME='g_consent' THEN
  SELECT payload INTO STRICT parent FROM platform_content_provider.g_ceiling WHERE id=(p#>>'{offer,ceiling,id}')::uuid FOR UPDATE;
  PERFORM platform_content_provider.g_exact('g_ceiling',p#>'{offer,ceiling}');
  b:=p->'policy';
  IF p#>'{offer,binding}' IS DISTINCT FROM parent->'binding'
    OR p#>>'{confirmed,offer_digest}' IS DISTINCT FROM platform_content_provider.g_digest(p->'offer')
    OR b->'approval' IS DISTINCT FROM p#>'{offer,ceiling}'
    OR p#>>'{offer,schema_version}' IS DISTINCT FROM 'content-budget-offer/2'
    OR p#>>'{offer,actor_id}' IS DISTINCT FROM parent->>'actor_id'
    OR p#>>'{offer,asset_id}' IS DISTINCT FROM parent->>'asset_id'
    OR p#>>'{offer,generation_id}' IS DISTINCT FROM parent->>'generation_id'
    OR p#>>'{offer,purpose}' IS DISTINCT FROM parent->>'purpose'
    OR b->>'owner_id' IS DISTINCT FROM parent->>'actor_id' OR b->>'asset_id' IS DISTINCT FROM parent->>'asset_id'
    OR b->>'generation_id' IS DISTINCT FROM parent->>'generation_id' OR b->>'purpose' IS DISTINCT FROM parent->>'purpose'
    OR b->>'issued_at' IS DISTINCT FROM p->>'created_at'
    OR (p#>>'{confirmed,expires_at}')::timestamptz>(p#>>'{offer,bounds,expires_at}')::timestamptz
    OR (p#>>'{offer,bounds,expires_at}')::timestamptz>(parent#>>'{bounds,expires_at}')::timestamptz
    OR b->>'expires_at' IS DISTINCT FROM p#>>'{confirmed,expires_at}'
    OR (b->>'expires_at')::timestamptz<=clock_timestamp()
  THEN RAISE EXCEPTION 'G consent scope'; END IF;
  FOREACH k IN ARRAY ARRAY['currency','rate_numerator','rate_denominator'] LOOP
    IF b->k IS DISTINCT FROM parent->k OR p->'offer'->k IS DISTINCT FROM parent->k THEN RAISE EXCEPTION 'G tariff'; END IF;
  END LOOP;
  FOREACH k IN ARRAY ARRAY['max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens'] LOOP
   IF jsonb_typeof(p->'confirmed'->k) IS DISTINCT FROM 'number' OR p->'confirmed'->>k !~ '^[1-9][0-9]*$'
     OR b->k IS DISTINCT FROM p->'confirmed'->k THEN RAISE EXCEPTION 'G confirmation bounds'; END IF;
   n:=(p->'confirmed'->>k)::numeric;
   IF n>(p#>ARRAY['offer','bounds',k])::numeric OR (p#>ARRAY['offer','bounds',k])::numeric>(parent->'bounds'->>k)::numeric THEN RAISE EXCEPTION 'G increase'; END IF;
   IF k<>'request_max_tokens' THEN
    SELECT coalesce(sum((payload->'policy'->>k)::numeric),0) INTO s FROM platform_content_provider.g_consent WHERE payload#>>'{offer,ceiling,id}'=parent->>'id';
    IF s+n>(parent->'bounds'->>k)::numeric THEN RAISE EXCEPTION 'G ceiling exhausted'; END IF;
   END IF;
  END LOOP;
 ELSIF TG_TABLE_NAME='g_manifest' THEN
  parent:=platform_content_provider.g_exact('g_qualification',p->'transform');
  IF p->>'profile' NOT IN ('rc2-exact-text-manifest/1','rc2-source-manifest/2')
   OR p->>'purpose' NOT IN ('document_embedding','query_embedding')
   OR jsonb_typeof(p->'envelopes') IS DISTINCT FROM 'array' OR jsonb_array_length(p->'envelopes') NOT BETWEEN 1 AND 100
   OR (SELECT count(DISTINCT v->>'digest') FROM jsonb_array_elements(p->'envelopes') v)<>jsonb_array_length(p->'envelopes')
  THEN RAISE EXCEPTION 'G manifest'; END IF;
  IF p->>'profile'='rc2-source-manifest/2' THEN
   IF p->>'purpose' IS DISTINCT FROM 'document_embedding' OR parent->>'kind' IS DISTINCT FROM 'transform'
    OR NOT ((parent->>'provenance'='operator_reviewed_measurement' AND parent->'checks' @> '["exact_source_batches","no_trimming","no_cache_omission","fixed_parser_configuration","policy:rc2-md-heading-paragraph-map/1","cl100k_asset_and_byte_bpe_verified","general_512_zero_overlap_children_context_fixed","mapped_readback_and_embedding_envelopes_measured"]'::jsonb)
      OR (parent->>'provenance'='operator_reviewed_pre_dispatch' AND parent->'checks' @> '["source_batches_declared","untrimmed_inputs_required","complete_envelopes_required","fixed_parser_configuration","policy:rc2-md-heading-paragraph-map/1","cl100k_asset_and_byte_bpe_verified","general_512_zero_overlap_children_context_fixed","mapped_readback_and_embedding_envelopes_required"]'::jsonb))
    OR jsonb_array_length(parent->'checks')<>8
    OR jsonb_typeof(p->'mapped_sources') IS DISTINCT FROM 'array' OR jsonb_array_length(p->'mapped_sources') NOT BETWEEN 1 AND 20
    OR (SELECT count(DISTINCT item.value->>'source_id') FROM jsonb_array_elements(p->'mapped_sources') AS item(value))<>jsonb_array_length(p->'mapped_sources')
    OR (SELECT count(DISTINCT item.value->>'file_id') FROM jsonb_array_elements(p->'mapped_sources') AS item(value))<>jsonb_array_length(p->'mapped_sources')
   THEN RAISE EXCEPTION 'H qualified mapping required'; END IF;
   SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=(p->>'generation_id')::uuid;
   IF p->>'source_digest' IS DISTINCT FROM g.source_digest OR p->>'configuration_digest' IS DISTINCT FROM g.configuration_digest
   THEN RAISE EXCEPTION 'H generation mismatch'; END IF;
   FOR mapped IN SELECT value FROM jsonb_array_elements(p->'mapped_sources') LOOP
    IF jsonb_typeof(mapped) IS DISTINCT FROM 'object' OR NOT (mapped ?& ARRAY['source_id','file_id','mapping'])
      OR mapped - ARRAY['source_id','file_id','mapping']<>'{}'::jsonb THEN RAISE EXCEPTION 'H declaration shape'; END IF;
    SELECT * INTO STRICT src FROM platform_content.source WHERE id=(mapped->>'source_id')::uuid
      AND asset_id=g.asset_id AND revision=g.source_revision;
    SELECT * INTO STRICT f FROM platform_content.file WHERE id=src.file_id;
    IF mapped->>'file_id' IS DISTINCT FROM f.id::text OR f.media_type<>'text/markdown' OR f.disabled
      OR f.environment<>'TEST' OR f.byte_length NOT BETWEEN 1 AND 512
      OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p->'sources') AS source(value)
       WHERE source.value->>'id'=f.id::text AND source.value->>'sha256'=f.sha256)
    THEN RAISE EXCEPTION 'H source mismatch'; END IF;
    blocks:=regexp_match(convert_from(f.content,'UTF8'), E'^(#{1,6} [A-Za-z0-9㐀-䶿一-鿿][A-Za-z0-9㐀-䶿一-鿿 ，。、；：！？,;!?]*)\n\n([A-Za-z0-9㐀-䶿一-鿿][A-Za-z0-9㐀-䶿一-鿿 ，。、；：！？,;!?]*)(\n?)$');
    IF blocks IS NULL OR right(blocks[1],1)=' ' OR right(blocks[2],1)=' '
      OR position('  ' in blocks[1])>0 OR position('  ' in blocks[2])>0
      OR convert_to(blocks[1]||E'\n\n'||blocks[2]||blocks[3],'UTF8') IS DISTINCT FROM f.content
    THEN RAISE EXCEPTION 'H source grammar'; END IF;
    extracted:=convert_to(blocks[1]||E'\n'||blocks[2],'UTF8');
    first_end:=octet_length(convert_to(blocks[1],'UTF8'))+1; body_start:=first_end+1;
    body_end:=body_start+octet_length(convert_to(blocks[2],'UTF8'));
    segment_list:=jsonb_build_array(
      jsonb_build_object('kind','copy','source_start',0,'source_end',first_end,'extracted_start',0,'extracted_end',first_end),
      jsonb_build_object('kind','omit_separator','source_start',first_end,'source_end',body_start,'extracted_start',first_end,'extracted_end',first_end),
      jsonb_build_object('kind','copy','source_start',body_start,'source_end',body_end,'extracted_start',first_end,'extracted_end',octet_length(extracted)));
    IF blocks[3]=E'\n' THEN segment_list:=segment_list||jsonb_build_array(jsonb_build_object('kind','omit_separator','source_start',body_end,'source_end',body_end+1,'extracted_start',octet_length(extracted),'extracted_end',octet_length(extracted))); END IF;
    expected_mapping:=jsonb_build_object('policy','rc2-md-heading-paragraph-map/1','source_sha256',f.sha256,'source_bytes',f.byte_length,
      'extracted_sha256',encode(sha256(extracted),'hex'),'extracted_bytes',octet_length(extracted),'segments',segment_list,'transform',p->'transform');
    IF mapped->'mapping' IS DISTINCT FROM expected_mapping
      OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p->'envelopes') AS envelope(value)
        WHERE envelope.value->>'digest'=platform_content_provider.g_digest(jsonb_build_array(convert_from(extracted,'UTF8')))
        AND envelope.value->>'items'='1' AND envelope.value->>'input_bytes'=octet_length(extracted)::text)
    THEN RAISE EXCEPTION 'H predispatch mapping mismatch'; END IF;
   END LOOP;
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION platform_content_provider.g_guard_test_security() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; engine jsonb; network jsonb; inc jsonb; binding jsonb; w jsonb; nw jsonb; renewal jsonb;
BEGIN
 IF TG_TABLE_NAME='g_qualification' THEN
  PERFORM platform_content_provider.g_check_test_security(p);
  RETURN NEW;
 END IF;
 IF TG_TABLE_NAME='g_incarnation' THEN inc:=p;
 ELSE
  binding:=platform_content_provider.g_exact('g_binding',p->'binding');
  inc:=platform_content_provider.g_exact('g_incarnation',binding->'incarnation');
 END IF;
 IF p ? 'revalidation' THEN renewal:=platform_content_provider.g_revalidation_exact(p->'revalidation'); END IF;
 engine:=platform_content_provider.g_exact('g_qualification',platform_content_provider.g_revalidation_proof(renewal,inc->'qualification'));
 network:=platform_content_provider.g_exact('g_qualification',platform_content_provider.g_revalidation_proof(renewal,inc->'network_proof'));
 w:=platform_content_provider.g_check_test_security(engine);
 nw:=platform_content_provider.g_check_test_security(network);
 IF w IS DISTINCT FROM nw THEN RAISE EXCEPTION 'mixed TEST security acceptance'; END IF;
 IF w IS NULL THEN RETURN NEW; END IF;
 IF engine->>'kind' IS DISTINCT FROM 'engine' OR network->>'kind' IS DISTINCT FROM 'network'
  OR w->>'engine_instance' IS DISTINCT FROM inc->>'engine_instance'
  OR w->'engine_artifact' IS DISTINCT FROM inc->'engine_artifact'
  OR coalesce((renewal->>'issued_at')::timestamptz,(inc->>'issued_at')::timestamptz)<(w->>'issued_at')::timestamptz
  OR coalesce((renewal->>'expires_at')::timestamptz,(inc->>'expires_at')::timestamptz)>(w->>'expires_at')::timestamptz
 THEN RAISE EXCEPTION 'TEST security incarnation mismatch'; END IF;
 IF TG_TABLE_NAME='g_ceiling' AND (
  p->>'actor_id' IS DISTINCT FROM w->>'actor_id'
  OR p->>'asset_id' IS DISTINCT FROM w->>'asset_id'
  OR p->>'generation_id' IS DISTINCT FROM w->>'generation_id'
  OR (p#>>'{bounds,expires_at}')::timestamptz>(w->>'expires_at')::timestamptz)
 THEN RAISE EXCEPTION 'TEST security ceiling mismatch'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION platform_content_provider.guard_admission() RETURNS trigger LANGUAGE plpgsql AS $$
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
   'issued_at','expires_at','deadline_seconds','revalidation'] <> '{}'::jsonb
   OR coalesce(p->>'profile' NOT IN ('content-embedding-broker/1','content-embedding-broker/2'),true) OR p->'policy' IS DISTINCT FROM b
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
 IF p ? 'revalidation' AND (p->>'profile' IS DISTINCT FROM 'content-embedding-broker/2'
   OR c->>'purpose' IS DISTINCT FROM 'query_embedding'
   OR NOT platform_content_provider.exact_ref(p->'revalidation'))
 THEN RAISE EXCEPTION 'G revalidation query only'; END IF;
 FOREACH k IN ARRAY ARRAY['model','credential','model_qualification','source_manifest','engine_egress',
   'provider_egress','engine_artifact','network_proof','engine_binding'] LOOP
   IF NOT platform_content_provider.exact_ref(p->k) THEN RAISE EXCEPTION 'content provider proof'; END IF;
 END LOOP;
 IF (SELECT count(DISTINCT p->refs.ref_key->>'id') FROM unnest(ARRAY['credential','model_qualification',
   'source_manifest','engine_egress','provider_egress','engine_artifact','network_proof','engine_binding']) AS refs(ref_key))<>(CASE WHEN p->'engine_egress'=p->'provider_egress' THEN 7 ELSE 8 END)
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
CREATE OR REPLACE FUNCTION platform_content.guard_live_test_security() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE engine jsonb; producer jsonb; w jsonb; renewal jsonb; m jsonb:=NEW.payload->'material';
BEGIN
 SELECT payload INTO engine FROM platform_content_provider.g_qualification
  WHERE id=(m#>>'{engine_qualification,id}')::uuid;
 IF NOT (m ? 'security_waiver') AND NOT coalesce(engine ? 'security_waiver',false) THEN RETURN NEW; END IF;
 IF m ? 'revalidation' THEN renewal:=platform_content_provider.g_revalidation_exact(m->'revalidation'); END IF;
 engine:=platform_content_provider.g_exact('g_qualification',platform_content_provider.g_revalidation_proof(renewal,m->'engine_qualification'));
 w:=platform_content_provider.g_check_test_security(engine);
 producer:=platform_content_provider.g_exact('g_consent',m->'issuer');
 IF w IS NULL OR m->'security_waiver' IS DISTINCT FROM w
  OR engine->>'kind' IS DISTINCT FROM 'engine'
  OR w->>'actor_id' IS DISTINCT FROM producer#>>'{offer,actor_id}'
  OR w->>'asset_id' IS DISTINCT FROM producer#>>'{offer,asset_id}'
  OR w->>'generation_id' IS DISTINCT FROM producer#>>'{offer,generation_id}'
  OR w->>'source_digest' IS DISTINCT FROM producer#>>'{offer,source_digest}'
  OR w->>'configuration_digest' IS DISTINCT FROM producer#>>'{offer,configuration_digest}'
  OR w->>'generation_id' IS DISTINCT FROM NEW.generation_id::text
  OR w->>'asset_id' IS DISTINCT FROM m->>'asset_id'
  OR w->>'source_digest' IS DISTINCT FROM m->>'source_digest'
  OR w->>'configuration_digest' IS DISTINCT FROM m->>'configuration_digest'
  OR NEW.issued_at<(w->>'issued_at')::timestamptz
  OR NEW.expires_at>(w->>'expires_at')::timestamptz
 THEN RAISE EXCEPTION 'live TEST security acceptance mismatch'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION platform_content.guard_live_qualification() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE g platform_content.configured_generation; config jsonb; w jsonb; m jsonb:=NEW.payload->'material'; producer jsonb; b jsonb;
BEGIN
    SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
    SELECT configuration INTO STRICT config FROM platform_content.configuration_snapshot
      WHERE id=g.configuration_id AND revision=g.configuration_revision;
    IF (NEW.payload#>>'{material,asset_id}')::uuid IS DISTINCT FROM g.asset_id
       OR (NEW.payload#>>'{material,source_revision}')::integer IS DISTINCT FROM g.source_revision
       OR NEW.payload#>>'{material,source_digest}' IS DISTINCT FROM g.source_digest
       OR NEW.payload#>>'{material,configuration_digest}' IS DISTINCT FROM g.configuration_digest
       OR NEW.payload#>'{material,processing}' IS DISTINCT FROM config->'processing'
       OR NEW.payload#>'{material,embedding,model}' IS DISTINCT FROM config->'embedding'
       OR NEW.payload#>'{material,egress}' IS DISTINCT FROM config->'egress'
       OR NEW.payload#>>'{material,profile,id}' IS DISTINCT FROM config#>>'{engine,id}'
       OR NEW.payload#>>'{material,profile,revision}' IS DISTINCT FROM config#>>'{engine,revision}'
       OR NEW.payload#>'{material,reranker}' IS DISTINCT FROM 'null'::jsonb
       OR NEW.issued_at>clock_timestamp() OR NEW.expires_at<=clock_timestamp() THEN
        RAISE EXCEPTION 'invalid live qualification';
    END IF;
    IF m ? 'revalidation' THEN
      w:=platform_content_provider.g_revalidation_exact(m->'revalidation');
      producer:=platform_content_provider.g_exact('g_consent',m->'issuer');
      b:=platform_content_provider.g_exact('g_binding',w->'binding');
      IF w->>'actor_id' IS DISTINCT FROM NEW.actor_id::text OR w->>'asset_id' IS DISTINCT FROM g.asset_id::text
       OR w->>'generation_id' IS DISTINCT FROM NEW.generation_id::text
       OR NEW.issued_at IS DISTINCT FROM (w->>'issued_at')::timestamptz
       OR NEW.expires_at>(w->>'expires_at')::timestamptz
       OR producer#>'{offer,binding}' IS DISTINCT FROM w->'binding'
       OR m->'engine_qualification' IS DISTINCT FROM w#>'{proofs,0,original}'
       OR m#>'{embedding,qualification}' IS DISTINCT FROM b->'model_qualification'
       OR m#>'{embedding,credential}' IS DISTINCT FROM b->'credential'
       OR m#>'{embedding,credential_generation}' IS DISTINCT FROM b->'credential_generation'
       OR m#>'{embedding,budget}' IS DISTINCT FROM platform_content_provider.g_ref(producer->'policy')
      THEN RAISE EXCEPTION 'G revalidation live qualification scope'; END IF;
    END IF;
    RETURN NEW;
END $$;
