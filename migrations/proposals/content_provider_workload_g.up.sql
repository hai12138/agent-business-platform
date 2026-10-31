-- UNREGISTERED approved G1/G2 proposal, follows F and 0079 proposals. No startup DDL.
CREATE FUNCTION platform_content_provider.g_canonical(v jsonb) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT AS $$ DECLARE r text; BEGIN
 CASE jsonb_typeof(v)
 WHEN 'object' THEN SELECT '{'||coalesce(string_agg(to_jsonb(key)::text||':'||platform_content_provider.g_canonical(value),',' ORDER BY key COLLATE "C"),'')||'}' INTO r FROM jsonb_each(v);
 WHEN 'array' THEN SELECT '['||coalesce(string_agg(platform_content_provider.g_canonical(value),',' ORDER BY ord),'')||']' INTO r FROM jsonb_array_elements(v) WITH ORDINALITY x(value,ord);
 ELSE r:=v::text; END CASE; RETURN r;
END $$;
CREATE FUNCTION platform_content_provider.g_digest(v jsonb) RETURNS text LANGUAGE sql IMMUTABLE STRICT AS $$
 SELECT encode(sha256(convert_to(platform_content_provider.g_canonical(v),'UTF8')),'hex') $$;
CREATE FUNCTION platform_content_provider.g_ref(v jsonb) RETURNS jsonb LANGUAGE sql IMMUTABLE STRICT AS $$
 SELECT jsonb_build_object('id',v->'id','revision',v->'revision','sha256',platform_content_provider.g_digest(v)) $$;
CREATE TABLE platform_content_provider.g_qualification (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','provenance','kind','subject_digest','tokens_per_byte','tokens_per_item','artifact_digests','checks','reviewer_id','review_digest','issued_at','expires_at']
 AND payload - ARRAY['id','revision','provenance','kind','subject_digest','tokens_per_byte','tokens_per_item','artifact_digests','checks','reviewer_id','review_digest','issued_at','expires_at']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE TRIGGER immutable_g_qualification BEFORE UPDATE OR DELETE ON platform_content_provider.g_qualification
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TABLE platform_content_provider.g_incarnation (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','profile','engine_instance','token_digest','broker_endpoint','engine_artifact','network_proof','qualification','issued_at','expires_at']
 AND payload - ARRAY['id','revision','profile','engine_instance','token_digest','broker_endpoint','engine_artifact','network_proof','qualification','issued_at','expires_at']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE TRIGGER immutable_g_incarnation BEFORE UPDATE OR DELETE ON platform_content_provider.g_incarnation
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TABLE platform_content_provider.g_binding (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','incarnation','provider_instance','dataset_tenant_model_ref','wire_model','model','provider','upstream_model','endpoint','allowed_addresses','dimensions','credential','credential_generation','model_qualification','configuration_readback','transform_qualification','processing','provider_destination_id','provider_egress','engine_destination_id','engine_endpoint','engine_egress','issued_at','expires_at']
 AND payload - ARRAY['id','revision','incarnation','provider_instance','dataset_tenant_model_ref','wire_model','model','provider','upstream_model','endpoint','allowed_addresses','dimensions','credential','credential_generation','model_qualification','configuration_readback','transform_qualification','processing','provider_destination_id','provider_egress','engine_destination_id','engine_endpoint','engine_egress','issued_at','expires_at']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE TRIGGER immutable_g_binding BEFORE UPDATE OR DELETE ON platform_content_provider.g_binding
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TABLE platform_content_provider.g_ceiling (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','actor_id','asset_id','generation_id','purpose','binding','classification','bounds','rate_numerator','rate_denominator','currency','tariff_qualification','reviewed_evidence','issued_at']
 AND payload - ARRAY['id','revision','actor_id','asset_id','generation_id','purpose','binding','classification','bounds','rate_numerator','rate_denominator','currency','tariff_qualification','reviewed_evidence','issued_at']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE TRIGGER immutable_g_ceiling BEFORE UPDATE OR DELETE ON platform_content_provider.g_ceiling
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TABLE platform_content_provider.g_consent (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','offer','confirmed','policy','trace_id','created_at']
 AND payload - ARRAY['id','revision','offer','confirmed','policy','trace_id','created_at']='{}'::jsonb
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE TRIGGER immutable_g_consent BEFORE UPDATE OR DELETE ON platform_content_provider.g_consent
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TABLE platform_content_provider.g_manifest (
 id uuid PRIMARY KEY, payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 CHECK(jsonb_typeof(payload)='object' AND payload ?& ARRAY['id','revision','profile','generation_id','source_digest','configuration_digest','purpose','transform','sources','envelopes','query_digest']
 AND ((payload->>'profile'='rc2-exact-text-manifest/1' AND payload - ARRAY['id','revision','profile','generation_id','source_digest','configuration_digest','purpose','transform','sources','envelopes','query_digest']='{}'::jsonb)
 OR (payload->>'profile'='rc2-source-manifest/2' AND payload ? 'mapped_sources' AND payload - ARRAY['id','revision','profile','generation_id','source_digest','configuration_digest','purpose','transform','sources','envelopes','query_digest','mapped_sources']='{}'::jsonb))
 AND (payload->>'id')::uuid IS NOT DISTINCT FROM id
 AND jsonb_typeof(payload->'revision')='number' AND payload->>'revision' ~ '^[1-9][0-9]*$')
);
CREATE TRIGGER immutable_g_manifest BEFORE UPDATE OR DELETE ON platform_content_provider.g_manifest
 FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE UNIQUE INDEX g_incarnation_token ON platform_content_provider.g_incarnation((payload->>'token_digest'));
CREATE UNIQUE INDEX g_engine_incarnation ON platform_content_provider.g_incarnation((payload->>'engine_instance'));
CREATE UNIQUE INDEX g_wire_binding ON platform_content_provider.g_binding((payload#>>'{incarnation,id}'),(payload->>'wire_model'));
CREATE UNIQUE INDEX g_consent_command ON platform_content_provider.g_consent((payload#>>'{offer,actor_id}'),(payload#>>'{offer,command_key}'));
CREATE UNIQUE INDEX g_consent_policy ON platform_content_provider.g_consent((payload#>>'{policy,id}'));
CREATE TABLE platform_content_provider.g_revocation(fact_id uuid PRIMARY KEY,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT);
CREATE TABLE platform_content_provider.g_provision_attempt(
 incarnation_id uuid PRIMARY KEY REFERENCES platform_content_provider.g_incarnation(id) ON DELETE RESTRICT,
 plan_digest text NOT NULL CHECK(plan_digest ~ '^[0-9a-f]{64}$'), payload jsonb NOT NULL,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT);
CREATE TABLE platform_content_provider.g_admission_link(
 admission_id uuid PRIMARY KEY REFERENCES platform_content_provider.admission(id) ON DELETE RESTRICT,
 consent_id uuid NOT NULL UNIQUE REFERENCES platform_content_provider.g_consent(id) ON DELETE RESTRICT,
 binding_id uuid NOT NULL REFERENCES platform_content_provider.g_binding(id) ON DELETE RESTRICT,
 manifest_id uuid NOT NULL UNIQUE REFERENCES platform_content_provider.g_manifest(id) ON DELETE RESTRICT,
 lease_id uuid NOT NULL UNIQUE REFERENCES platform_content_provider.lease(id) ON DELETE RESTRICT,
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT);
CREATE TABLE platform_content_provider.g_ownership(
 incarnation_id uuid NOT NULL REFERENCES platform_content_provider.g_incarnation(id) ON DELETE RESTRICT,
 match_digest text NOT NULL CHECK(match_digest ~ '^[0-9a-f]{64}$'),
 admission_id uuid NOT NULL REFERENCES platform_content_provider.g_admission_link(admission_id) ON DELETE RESTRICT,
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id) ON DELETE RESTRICT,
 PRIMARY KEY(incarnation_id,match_digest),
 CHECK(payload ?& ARRAY['incarnation_id','match_digest','admission_id','binding_id','consent_id','lease_id','envelope_digest','trace_id'])
);
CREATE UNIQUE INDEX g_envelope_once ON platform_content_provider.g_ownership(admission_id,(payload->>'envelope_digest'));
CREATE TRIGGER immutable_g_revocation BEFORE UPDATE OR DELETE ON platform_content_provider.g_revocation FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TRIGGER immutable_g_provision_attempt BEFORE UPDATE OR DELETE ON platform_content_provider.g_provision_attempt FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TRIGGER immutable_g_admission_link BEFORE UPDATE OR DELETE ON platform_content_provider.g_admission_link FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE TRIGGER immutable_g_ownership BEFORE UPDATE OR DELETE ON platform_content_provider.g_ownership FOR EACH ROW EXECUTE FUNCTION platform_content_provider.immutable();
CREATE FUNCTION platform_content_provider.g_exact(tab text, ref jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE p jsonb; BEGIN
 IF tab NOT IN ('g_qualification','g_incarnation','g_binding','g_ceiling','g_consent','g_manifest') OR NOT platform_content_provider.exact_ref(ref) THEN RAISE EXCEPTION 'G invalid reference'; END IF;
 EXECUTE format('SELECT payload FROM platform_content_provider.%I WHERE id=$1',tab) INTO STRICT p USING (ref->>'id')::uuid;
 IF platform_content_provider.g_ref(p) IS DISTINCT FROM ref OR EXISTS(SELECT 1 FROM platform_content_provider.g_revocation WHERE fact_id=(ref->>'id')::uuid) THEN RAISE EXCEPTION 'G stale reference'; END IF;
 RETURN p;
END $$;
CREATE FUNCTION platform_content_provider.g_guard_fact() RETURNS trigger LANGUAGE plpgsql AS $$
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
  IF p->>'provenance' IS DISTINCT FROM 'operator_reviewed_measurement'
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
    OR NOT (parent->'checks' @> '["exact_source_batches","no_trimming","no_cache_omission","fixed_parser_configuration","policy:rc2-md-heading-paragraph-map/1","cl100k_asset_and_byte_bpe_verified","general_512_zero_overlap_children_context_fixed","mapped_readback_and_embedding_envelopes_measured"]'::jsonb)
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
CREATE TRIGGER guard_g_qualification BEFORE INSERT ON platform_content_provider.g_qualification FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_fact();
CREATE TRIGGER guard_g_incarnation BEFORE INSERT ON platform_content_provider.g_incarnation FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_fact();
CREATE TRIGGER guard_g_binding BEFORE INSERT ON platform_content_provider.g_binding FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_fact();
CREATE TRIGGER guard_g_ceiling BEFORE INSERT ON platform_content_provider.g_ceiling FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_fact();
CREATE TRIGGER guard_g_consent BEFORE INSERT ON platform_content_provider.g_consent FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_fact();
CREATE TRIGGER guard_g_manifest BEFORE INSERT ON platform_content_provider.g_manifest FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_fact();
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
   'issued_at','expires_at','deadline_seconds'] <> '{}'::jsonb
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
CREATE FUNCTION platform_content_provider.g_guard_link() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a jsonb; c jsonb; b jsonb; m jsonb; i jsonb; ceiling jsonb; ref jsonb; proof jsonb; l platform_content_provider.lease; k text;
BEGIN
 SELECT payload INTO STRICT a FROM platform_content_provider.admission WHERE id=NEW.admission_id;
 SELECT payload INTO STRICT c FROM platform_content_provider.g_consent WHERE id=NEW.consent_id;
 SELECT payload INTO STRICT b FROM platform_content_provider.g_binding WHERE id=NEW.binding_id;
 SELECT payload INTO STRICT m FROM platform_content_provider.g_manifest WHERE id=NEW.manifest_id;
 i:=platform_content_provider.g_exact('g_incarnation',b->'incarnation');
 SELECT * INTO STRICT l FROM platform_content_provider.lease WHERE id=NEW.lease_id;
 ceiling:=platform_content_provider.g_exact('g_ceiling',c#>'{offer,ceiling}');
 FOREACH ref IN ARRAY ARRAY[i->'qualification',i->'network_proof',b->'model_qualification',
   b->'transform_qualification',b->'configuration_readback',ceiling->'tariff_qualification',ceiling->'reviewed_evidence'] LOOP
  proof:=platform_content_provider.g_exact('g_qualification',ref);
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
  OR l.admission_id<>NEW.admission_id OR l.expires_at>(i->>'expires_at')::timestamptz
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
CREATE TRIGGER guard_g_link BEFORE INSERT ON platform_content_provider.g_admission_link FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_link();
CREATE FUNCTION platform_content_provider.g_guard_ownership() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE x platform_content_provider.g_admission_link; b jsonb; a jsonb; p jsonb:=NEW.payload;
BEGIN
 SELECT * INTO STRICT x FROM platform_content_provider.g_admission_link WHERE admission_id=NEW.admission_id;
 SELECT payload INTO STRICT b FROM platform_content_provider.g_binding WHERE id=x.binding_id;
 SELECT payload INTO STRICT a FROM platform_content_provider.admission WHERE id=x.admission_id;
 IF p - ARRAY['incarnation_id','match_digest','admission_id','binding_id','consent_id','lease_id','envelope_digest','trace_id']<>'{}'::jsonb
  OR (p->>'incarnation_id')::uuid IS DISTINCT FROM NEW.incarnation_id OR (b#>>'{incarnation,id}')::uuid IS DISTINCT FROM NEW.incarnation_id
  OR (p->>'admission_id')::uuid IS DISTINCT FROM x.admission_id OR (p->>'binding_id')::uuid IS DISTINCT FROM x.binding_id
  OR (p->>'consent_id')::uuid IS DISTINCT FROM x.consent_id OR (p->>'lease_id')::uuid IS DISTINCT FROM x.lease_id
  OR p->>'match_digest' IS DISTINCT FROM NEW.match_digest
  OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(a->'envelopes') e WHERE e->>'digest'=p->>'envelope_digest')
  OR NEW.match_digest IS DISTINCT FROM platform_content_provider.g_digest(jsonb_build_object('incarnation',NEW.incarnation_id,'model',b->>'wire_model','dimensions',b->'dimensions','input_digest',p->>'envelope_digest'))
 THEN RAISE EXCEPTION 'G permanent envelope ownership'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_ownership BEFORE INSERT ON platform_content_provider.g_ownership FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_guard_ownership();
CREATE FUNCTION platform_content_provider.g_closed_admission() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n bigint;
BEGIN
 IF NEW.payload->>'profile'='content-embedding-broker/2' THEN
  IF NOT EXISTS(SELECT 1 FROM platform_content_provider.g_admission_link WHERE admission_id=NEW.id) THEN RAISE EXCEPTION 'G missing side facts'; END IF;
  SELECT count(*) INTO n FROM platform_content_provider.g_ownership WHERE admission_id=NEW.id;
  IF n<>jsonb_array_length(NEW.payload->'envelopes') THEN RAISE EXCEPTION 'G incomplete ownership'; END IF;
 ELSIF EXISTS(SELECT 1 FROM platform_content_provider.g_admission_link WHERE admission_id=NEW.id) THEN RAISE EXCEPTION 'G wrong profile'; END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER closed_g_admission AFTER INSERT ON platform_content_provider.admission DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_content_provider.g_closed_admission();
