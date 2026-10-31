-- UNREGISTERED G rollback refuses all retained facts, never erases ownership.
LOCK TABLE platform_content_provider.admission, platform_content_provider.g_qualification,platform_content_provider.g_incarnation,platform_content_provider.g_binding,platform_content_provider.g_ceiling,platform_content_provider.g_consent,platform_content_provider.g_manifest,platform_content_provider.g_revocation,platform_content_provider.g_provision_attempt,platform_content_provider.g_admission_link,platform_content_provider.g_ownership IN ACCESS EXCLUSIVE MODE;
DO $$ DECLARE n text; found boolean; BEGIN FOREACH n IN ARRAY ARRAY['g_qualification','g_incarnation','g_binding','g_ceiling','g_consent','g_manifest','g_revocation','g_provision_attempt','g_admission_link','g_ownership'] LOOP EXECUTE format('SELECT EXISTS(SELECT 1 FROM platform_content_provider.%I)',n) INTO found; IF found THEN RAISE EXCEPTION 'retained G facts prevent down'; END IF; END LOOP; END $$;
DROP TRIGGER closed_g_admission ON platform_content_provider.admission;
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
DROP TABLE platform_content_provider.g_ownership,platform_content_provider.g_admission_link,platform_content_provider.g_provision_attempt,platform_content_provider.g_revocation,platform_content_provider.g_manifest,platform_content_provider.g_consent,platform_content_provider.g_ceiling,platform_content_provider.g_binding,platform_content_provider.g_incarnation,platform_content_provider.g_qualification;
DROP FUNCTION platform_content_provider.g_closed_admission(),platform_content_provider.g_guard_ownership(),platform_content_provider.g_guard_link(),platform_content_provider.g_guard_fact(),platform_content_provider.g_exact(text,jsonb),platform_content_provider.g_ref(jsonb),platform_content_provider.g_digest(jsonb),platform_content_provider.g_canonical(jsonb);
