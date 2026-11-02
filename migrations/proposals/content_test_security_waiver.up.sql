-- Approved TEST security acceptance and first-measurement proposal; not installed. Additive, unregistered TEST security acceptance proposal.
-- Requires the already-installed F/0079/G/publication proposals. Run in one caller transaction.
-- No grants, startup DDL, new tables, model calls or historical updates.
LOCK TABLE platform_content_provider.g_qualification,
 platform_content_provider.g_incarnation, platform_content_provider.g_ceiling,
 platform_content.live_qualification IN ACCESS EXCLUSIVE MODE;

ALTER TABLE platform_content_provider.g_qualification DROP CONSTRAINT g_qualification_check;
ALTER TABLE platform_content_provider.g_qualification ADD CONSTRAINT g_qualification_check CHECK(
 jsonb_typeof(payload)='object'
 AND payload ?& ARRAY['id','revision','provenance','kind','subject_digest','tokens_per_byte','tokens_per_item','artifact_digests','checks','reviewer_id','review_digest','issued_at','expires_at']
 AND payload - ARRAY['id','revision','provenance','kind','subject_digest','tokens_per_byte','tokens_per_item','artifact_digests','checks','reviewer_id','review_digest','issued_at','expires_at','security_waiver']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$');

CREATE FUNCTION platform_content_provider.g_check_test_security(p jsonb) RETURNS jsonb
LANGUAGE plpgsql AS $$
DECLARE w jsonb:=p->'security_waiver'; expected text[]; omitted text[]; actual text[];
 k text; g platform_content.configured_generation; a platform_content.asset; config jsonb;
BEGIN
 IF NOT (p ? 'security_waiver') THEN RETURN NULL; END IF;
 IF jsonb_typeof(w) IS DISTINCT FROM 'object'
  OR NOT (w ?& ARRAY['schema_version','environment','disposition','finding_status','open_findings',
    'decision_digest','scan_digest','accepted_by','engine_instance','engine_artifact','actor_id',
    'asset_id','generation_id','source_digest','configuration_digest','waived_checks','issued_at','expires_at'])
  OR w - ARRAY['schema_version','environment','disposition','finding_status','open_findings',
    'decision_digest','scan_digest','accepted_by','engine_instance','engine_artifact','actor_id',
    'asset_id','generation_id','source_digest','configuration_digest','waived_checks','issued_at','expires_at']<>'{}'::jsonb
  OR EXISTS(SELECT 1 FROM jsonb_each(w) x WHERE x.value='null'::jsonb)
  OR w->>'schema_version' IS DISTINCT FROM 'content-test-security-waiver/1'
  OR w->>'environment' IS DISTINCT FROM 'TEST'
  OR w->>'disposition' IS DISTINCT FROM 'accepted_test_only'
  OR w->>'finding_status' IS DISTINCT FROM 'OPEN'
  OR jsonb_typeof(w->'open_findings') IS DISTINCT FROM 'number'
  OR w->>'open_findings' !~ '^[1-9][0-9]*$' OR (w->>'open_findings')::numeric>10000
  OR NOT platform_content_provider.exact_ref(w->'engine_artifact')
  OR p->>'kind' NOT IN ('engine','network')
  OR w->>'accepted_by' IS DISTINCT FROM p->>'reviewer_id'
  OR w->>'decision_digest'=w->>'scan_digest'
  OR jsonb_typeof(w->'waived_checks') IS DISTINCT FROM 'array'
  OR jsonb_array_length(w->'waived_checks') NOT BETWEEN 1 AND 4
  OR NOT (w->'waived_checks' @> '["no_unresolved_security_gate"]'::jsonb)
  OR EXISTS(SELECT 1 FROM jsonb_array_elements(w->'waived_checks') x(value)
    WHERE jsonb_typeof(x.value)<>'string' OR x.value#>>'{}' NOT IN
     ('no_unresolved_security_gate','engine_only_broker','no_secret_or_input_logs','incarnation_isolated'))
  OR (SELECT count(DISTINCT value) FROM jsonb_array_elements(w->'waived_checks'))<>jsonb_array_length(w->'waived_checks')
  OR (w->>'issued_at')::timestamptz>(p->>'issued_at')::timestamptz
  OR (w->>'expires_at')::timestamptz<(p->>'expires_at')::timestamptz
  OR (w->>'expires_at')::timestamptz<=(w->>'issued_at')::timestamptz
  OR (w->>'expires_at')::timestamptz>(w->>'issued_at')::timestamptz+interval '24 hours'
  OR (p->>'issued_at')::timestamptz>clock_timestamp()
  OR (p->>'expires_at')::timestamptz<=clock_timestamp()
 THEN RAISE EXCEPTION 'invalid TEST security acceptance'; END IF;
 FOREACH k IN ARRAY ARRAY['decision_digest','scan_digest','source_digest','configuration_digest'] LOOP
  IF jsonb_typeof(w->k)<>'string' OR w->>k !~ '^[0-9a-f]{64}$'
  THEN RAISE EXCEPTION 'invalid TEST security digest'; END IF;
 END LOOP;
 FOREACH k IN ARRAY ARRAY['accepted_by','engine_instance','actor_id','asset_id','generation_id'] LOOP
  IF jsonb_typeof(w->k)<>'string' OR (w->>k)::uuid IS NULL
  THEN RAISE EXCEPTION 'invalid TEST security identity'; END IF;
 END LOOP;
 IF NOT (p->'artifact_digests' @> jsonb_build_array(w->>'decision_digest',w->>'scan_digest'))
 THEN RAISE EXCEPTION 'TEST security artifacts absent'; END IF;
 IF p->>'kind'='engine' THEN
  expected:=ARRAY['exact_artifact','public_api','no_unresolved_security_gate'];
  IF p->>'subject_digest' IS DISTINCT FROM w#>>'{engine_artifact,sha256}'
  THEN RAISE EXCEPTION 'TEST security artifact mismatch'; END IF;
 ELSE
  expected:=ARRAY['engine_only_broker','provider_only_platform','no_proxy','no_redirect','no_secret_or_input_logs','incarnation_isolated'];
 END IF;
 SELECT coalesce(array_agg(value),'{}'::text[]) INTO omitted
  FROM jsonb_array_elements_text(w->'waived_checks') x(value) WHERE value=ANY(expected);
 SELECT coalesce(array_agg(value ORDER BY value),'{}'::text[]) INTO expected
  FROM unnest(expected) x(value) WHERE NOT(value=ANY(omitted));
 IF cardinality(omitted)>0 THEN expected:=array_append(expected,'test_security_waiver'); END IF;
 IF jsonb_typeof(p->'checks') IS DISTINCT FROM 'array'
  OR EXISTS(SELECT 1 FROM jsonb_array_elements(p->'checks') x(value) WHERE jsonb_typeof(value)<>'string')
 THEN RAISE EXCEPTION 'invalid TEST security checks'; END IF;
 SELECT array_agg(value ORDER BY value) INTO actual FROM jsonb_array_elements_text(p->'checks') x(value);
 SELECT array_agg(value ORDER BY value) INTO expected FROM unnest(expected) x(value);
 IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'TEST security checks mismatch'; END IF;
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=(w->>'generation_id')::uuid;
 SELECT * INTO STRICT a FROM platform_content.asset WHERE id=g.asset_id;
 SELECT configuration INTO STRICT config FROM platform_content.configuration_snapshot
  WHERE id=g.configuration_id AND revision=g.configuration_revision;
 IF a.environment<>'TEST' OR a.disabled OR a.revision<>g.source_revision
  OR (w->>'asset_id')::uuid<>g.asset_id OR w->>'source_digest' IS DISTINCT FROM g.source_digest
  OR w->>'configuration_digest' IS DISTINCT FROM g.configuration_digest
  OR w->'engine_artifact' IS DISTINCT FROM config->'engine'
  OR NOT EXISTS(SELECT 1 FROM platform_identity.platform_users WHERE id=(w->>'actor_id')::uuid)
  OR NOT EXISTS(SELECT 1 FROM platform_identity.platform_users WHERE id=(w->>'accepted_by')::uuid)
 THEN RAISE EXCEPTION 'TEST security generation mismatch'; END IF;
 RETURN w;
END $$;

CREATE FUNCTION platform_content_provider.g_guard_test_security() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; engine jsonb; network jsonb; inc jsonb; binding jsonb; w jsonb; nw jsonb;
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
 engine:=platform_content_provider.g_exact('g_qualification',inc->'qualification');
 network:=platform_content_provider.g_exact('g_qualification',inc->'network_proof');
 w:=platform_content_provider.g_check_test_security(engine);
 nw:=platform_content_provider.g_check_test_security(network);
 IF w IS DISTINCT FROM nw THEN RAISE EXCEPTION 'mixed TEST security acceptance'; END IF;
 IF w IS NULL THEN RETURN NEW; END IF;
 IF engine->>'kind' IS DISTINCT FROM 'engine' OR network->>'kind' IS DISTINCT FROM 'network'
  OR w->>'engine_instance' IS DISTINCT FROM inc->>'engine_instance'
  OR w->'engine_artifact' IS DISTINCT FROM inc->'engine_artifact'
  OR (inc->>'issued_at')::timestamptz<(w->>'issued_at')::timestamptz
  OR (inc->>'expires_at')::timestamptz>(w->>'expires_at')::timestamptz
 THEN RAISE EXCEPTION 'TEST security incarnation mismatch'; END IF;
 IF TG_TABLE_NAME='g_ceiling' AND (
  p->>'actor_id' IS DISTINCT FROM w->>'actor_id'
  OR p->>'asset_id' IS DISTINCT FROM w->>'asset_id'
  OR p->>'generation_id' IS DISTINCT FROM w->>'generation_id'
  OR (p#>>'{bounds,expires_at}')::timestamptz>(w->>'expires_at')::timestamptz)
 THEN RAISE EXCEPTION 'TEST security ceiling mismatch'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER g_guard_test_security BEFORE INSERT ON platform_content_provider.g_qualification
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_test_security();
CREATE TRIGGER g_guard_test_security BEFORE INSERT ON platform_content_provider.g_incarnation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_test_security();
CREATE TRIGGER g_guard_test_security BEFORE INSERT ON platform_content_provider.g_ceiling
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_test_security();

CREATE FUNCTION platform_content.guard_live_test_security() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE engine jsonb; producer jsonb; w jsonb; m jsonb:=NEW.payload->'material';
BEGIN
 SELECT payload INTO engine FROM platform_content_provider.g_qualification
  WHERE id=(m#>>'{engine_qualification,id}')::uuid;
 IF NOT (m ? 'security_waiver') AND NOT coalesce(engine ? 'security_waiver',false) THEN RETURN NEW; END IF;
 engine:=platform_content_provider.g_exact('g_qualification',m->'engine_qualification');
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
CREATE TRIGGER guard_live_test_security BEFORE INSERT ON platform_content.live_qualification
 FOR EACH ROW EXECUTE FUNCTION platform_content.guard_live_test_security();

-- First-measurement portion, same transaction; no new tables.
LOCK TABLE platform_content_provider.g_qualification, platform_content_provider.g_binding,
 platform_content_provider.g_manifest IN ACCESS EXCLUSIVE MODE;
CREATE FUNCTION platform_content_provider.g_guard_pre_dispatch() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; expected text[]; actual text[]; inc jsonb; engine jsonb; q jsonb; k text;
BEGIN
 IF TG_TABLE_NAME='g_qualification' THEN
  IF p->>'provenance'<>'operator_reviewed_pre_dispatch' THEN RETURN NEW; END IF;
  IF p ? 'security_waiver' OR p->>'kind' NOT IN ('model','transform')
  THEN RAISE EXCEPTION 'invalid pre-dispatch review kind'; END IF;
  IF p->>'kind'='model' THEN
   expected:=ARRAY['exact_model_credential','embedding_dimensions_declared','finite_response_profile','token_bound_source_verified'];
  ELSE
   expected:=ARRAY['source_batches_declared','untrimmed_inputs_required','complete_envelopes_required','fixed_parser_configuration'];
   IF p->'checks' @> '["policy:rc2-md-heading-paragraph-map/1"]'::jsonb THEN
    expected:=expected||ARRAY['policy:rc2-md-heading-paragraph-map/1','cl100k_asset_and_byte_bpe_verified','general_512_zero_overlap_children_context_fixed','mapped_readback_and_embedding_envelopes_required'];
   END IF;
  END IF;
  IF jsonb_typeof(p->'checks') IS DISTINCT FROM 'array'
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(p->'checks') x(value) WHERE jsonb_typeof(value)<>'string')
  THEN RAISE EXCEPTION 'invalid pre-dispatch review checks'; END IF;
  SELECT array_agg(value ORDER BY value) INTO actual FROM jsonb_array_elements_text(p->'checks') x(value);
  SELECT array_agg(value ORDER BY value) INTO expected FROM unnest(expected) x(value);
  IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'pre-dispatch review checks mismatch'; END IF;
 ELSE
  inc:=platform_content_provider.g_exact('g_incarnation',p->'incarnation');
  engine:=platform_content_provider.g_exact('g_qualification',inc->'qualification');
  FOREACH k IN ARRAY ARRAY['model_qualification','transform_qualification'] LOOP
   q:=platform_content_provider.g_exact('g_qualification',p->k);
   IF q->>'provenance'='operator_reviewed_pre_dispatch'
    AND platform_content_provider.g_check_test_security(engine) IS NULL
   THEN RAISE EXCEPTION 'pre-dispatch review needs scoped TEST acceptance'; END IF;
  END LOOP;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_pre_dispatch BEFORE INSERT ON platform_content_provider.g_qualification
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_pre_dispatch();
CREATE TRIGGER guard_g_pre_dispatch BEFORE INSERT ON platform_content_provider.g_binding
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_pre_dispatch();

CREATE OR REPLACE FUNCTION platform_content_provider.g_guard_fact() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p jsonb:=NEW.payload; parent jsonb; b jsonb; k text; n numeric; s numeric; e jsonb;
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
  PERFORM platform_content_provider.g_exact('g_qualification',p->'reviewed_evidence');
  PERFORM platform_content_provider.g_exact('g_qualification',p->'tariff_qualification');
  IF p->>'purpose' NOT IN ('document_embedding','query_embedding')
    OR p->>'classification' NOT IN ('Public','Internal','Sensitive','Restricted')
    OR (p#>>'{bounds,expires_at}')::timestamptz>least((p->>'issued_at')::timestamptz+interval '24 hours',(parent->>'expires_at')::timestamptz)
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
