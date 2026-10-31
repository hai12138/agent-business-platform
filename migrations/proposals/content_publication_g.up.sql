-- Approved G3 owned qualification proposal only. No registration, grants or startup DDL.
CREATE TABLE platform_content.live_source_validation (
 id uuid PRIMARY KEY, generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id),
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id), attempt_id uuid NOT NULL,
 fence uuid NOT NULL, digest text NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
 UNIQUE(generation_id,attempt_id,fence), UNIQUE(id,generation_id),
 CHECK((payload->>'id')::uuid IS NOT DISTINCT FROM id
   AND (payload->>'generation_id')::uuid IS NOT DISTINCT FROM generation_id
   AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
   AND (payload->>'attempt_id')::uuid IS NOT DISTINCT FROM attempt_id
   AND (payload->>'fence')::uuid IS NOT DISTINCT FROM fence)
);
CREATE TABLE platform_content.live_publication_command (
 id uuid PRIMARY KEY, asset_id uuid NOT NULL REFERENCES platform_content.asset(id),
 generation_id uuid NOT NULL REFERENCES platform_content.configured_generation(id),
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id), command_key uuid NOT NULL,
 operation text NOT NULL CHECK(operation IN ('prepare_publication','publish','process','verify_process')),
 qualification_id uuid NOT NULL, request_digest text NOT NULL CHECK(request_digest ~ '^[0-9a-f]{64}$'),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
 UNIQUE(asset_id,actor_id,command_key),
 FOREIGN KEY(qualification_id,generation_id,actor_id) REFERENCES platform_content.live_qualification(id,generation_id,actor_id),
 CHECK((payload->>'id')::uuid IS NOT DISTINCT FROM id
   AND (payload->>'asset_id')::uuid IS NOT DISTINCT FROM asset_id
   AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
   AND (payload#>>'{body,generation_id}')::uuid IS NOT DISTINCT FROM generation_id
   AND (payload#>>'{body,idempotency_key}')::uuid IS NOT DISTINCT FROM command_key
   AND payload#>>'{body,operation}' IS NOT DISTINCT FROM operation
   AND (payload->>'qualification_id')::uuid IS NOT DISTINCT FROM qualification_id
   AND payload->>'request_digest' IS NOT DISTINCT FROM request_digest)
);
CREATE FUNCTION platform_content.guard_g_publication_command() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE g platform_content.configured_generation; q platform_content.live_qualification;
 b jsonb; keys text[];
BEGIN
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
 SELECT * INTO STRICT q FROM platform_content.live_qualification WHERE id=NEW.qualification_id;
 b:=NEW.payload->'body';
 IF NEW.payload-ARRAY['id','asset_id','actor_id','trace_id','request_digest','body','qualification_id','created_at']<>'{}'::jsonb
   OR NEW.payload->>'trace_id' IS NULL OR NEW.payload->>'created_at' IS NULL
   OR jsonb_typeof(b) IS DISTINCT FROM 'object'
   OR g.asset_id<>NEW.asset_id OR (b->>'expected_revision')::integer IS DISTINCT FROM g.source_revision
   OR q.expires_at<=clock_timestamp() OR q.issued_at>clock_timestamp()
   OR EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation WHERE qualification_id=q.id) THEN
   RAISE EXCEPTION 'invalid G command scope'; END IF;
 keys:=ARRAY['operation','generation_id','expected_revision','idempotency_key'];
 IF NEW.operation='prepare_publication' THEN
   keys:=keys||ARRAY['business_id','business_revision','requirement_ids'];
   IF b->>'business_id' IS NULL OR b->>'business_revision' IS NULL
     OR jsonb_typeof(b->'requirement_ids') IS DISTINCT FROM 'array'
     OR jsonb_array_length(b->'requirement_ids') NOT BETWEEN 1 AND 300
     OR (SELECT count(DISTINCT value) FROM jsonb_array_elements(b->'requirement_ids'))<>jsonb_array_length(b->'requirement_ids') THEN
     RAISE EXCEPTION 'invalid G requirements selection'; END IF;
 ELSIF NEW.operation='publish' THEN
   keys:=keys||ARRAY['report_id','report_digest','confirmations'];
   IF b->>'report_id' IS NULL OR b->>'report_digest' IS NULL
     OR b->>'report_digest' !~ '^[0-9a-f]{64}$'
     OR jsonb_typeof(b->'confirmations') IS DISTINCT FROM 'array'
     OR jsonb_array_length(b->'confirmations') NOT BETWEEN 1 AND 300 THEN
     RAISE EXCEPTION 'invalid G confirmation'; END IF;
 ELSIF NEW.operation='process' THEN
   keys:=keys||ARRAY['budget'];
   IF jsonb_typeof(b->'budget') IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'budget confirmation required'; END IF;
 END IF;
 IF b-keys<>'{}'::jsonb THEN RAISE EXCEPTION 'unknown G command field'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_publication_command BEFORE INSERT ON platform_content.live_publication_command
 FOR EACH ROW EXECUTE FUNCTION platform_content.guard_g_publication_command();
CREATE TABLE platform_content.live_publication_claim (
 command_id uuid PRIMARY KEY REFERENCES platform_content.live_publication_command(id),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id)
);
CREATE TABLE platform_content.live_validation_report (
 id uuid PRIMARY KEY, command_id uuid NOT NULL UNIQUE REFERENCES platform_content.live_publication_claim(command_id),
 asset_id uuid NOT NULL, generation_id uuid NOT NULL, source_revision integer NOT NULL,
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
 business_id uuid NOT NULL, business_revision integer NOT NULL,
 validation_id uuid NOT NULL, completion_id uuid NOT NULL, qualification_id uuid NOT NULL,
 digest text NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'), payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
 FOREIGN KEY(asset_id,source_revision) REFERENCES platform_content.asset_revision(asset_id,revision),
 FOREIGN KEY(validation_id,generation_id) REFERENCES platform_content.live_source_validation(id,generation_id),
 FOREIGN KEY(completion_id,generation_id) REFERENCES platform_content.live_completion(id,generation_id),
 FOREIGN KEY(qualification_id,generation_id,actor_id) REFERENCES platform_content.live_qualification(id,generation_id,actor_id),
 FOREIGN KEY(business_id,business_revision) REFERENCES platform_business.revisions(business_id,number),
 UNIQUE(id,digest),
 CHECK((payload#>>'{report,id}')::uuid IS NOT DISTINCT FROM id
   AND payload#>>'{report,digest}' IS NOT DISTINCT FROM digest
   AND (payload#>>'{report,asset_id}')::uuid IS NOT DISTINCT FROM asset_id
   AND (payload#>>'{report,generation_id}')::uuid IS NOT DISTINCT FROM generation_id
   AND (payload#>>'{report,source_revision}')::integer IS NOT DISTINCT FROM source_revision
   AND (payload#>>'{report,business_id}')::uuid IS NOT DISTINCT FROM business_id
   AND (payload#>>'{report,business_revision}')::integer IS NOT DISTINCT FROM business_revision
   AND (payload->>'command_id')::uuid IS NOT DISTINCT FROM command_id
   AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id
   AND (payload#>>'{completion,id}')::uuid IS NOT DISTINCT FROM completion_id
   AND (payload#>>'{qualification,id}')::uuid IS NOT DISTINCT FROM qualification_id)
);
CREATE TABLE platform_content.live_coverage_acceptance (
 id uuid PRIMARY KEY, command_id uuid NOT NULL UNIQUE REFERENCES platform_content.live_publication_claim(command_id),
 report_id uuid NOT NULL, report_digest text NOT NULL,
 publication_id uuid NOT NULL UNIQUE REFERENCES platform_content.live_publication(id),
 actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id),
 digest text NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 coverage jsonb NOT NULL CHECK(jsonb_typeof(coverage)='array' AND jsonb_array_length(coverage) BETWEEN 1 AND 300),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id),
 FOREIGN KEY(report_id,report_digest) REFERENCES platform_content.live_validation_report(id,digest),
 CHECK((payload->>'id')::uuid IS NOT DISTINCT FROM id
   AND (payload->>'command_id')::uuid IS NOT DISTINCT FROM command_id
   AND (payload->>'report_id')::uuid IS NOT DISTINCT FROM report_id
   AND payload->>'report_digest' IS NOT DISTINCT FROM report_digest
   AND (payload->>'actor_id')::uuid IS NOT DISTINCT FROM actor_id)
);
CREATE TABLE platform_content.live_publication_result (
 command_id uuid PRIMARY KEY REFERENCES platform_content.live_publication_claim(command_id),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 event_id uuid NOT NULL UNIQUE REFERENCES platform_content.outbox(id)
);
CREATE FUNCTION platform_content.guard_g_source_validation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE g platform_content.configured_generation; j jsonb; q jsonb; f platform_content.file;
 s platform_content.source; item jsonb; proof jsonb; a jsonb; fid jsonb; declared jsonb; manifest jsonb;
 total integer; expected integer; mapping_sha text;
BEGIN
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
 SELECT state INTO STRICT j FROM platform_content.processing_journal
   WHERE intent_id=(NEW.payload->>'target_id')::uuid AND state_revision=(NEW.payload->>'state_revision')::integer;
 IF j->>'generation_id' IS DISTINCT FROM NEW.generation_id::text
   OR j->>'attempt_id' IS DISTINCT FROM NEW.attempt_id::text OR j->>'fence' IS DISTINCT FROM NEW.fence::text
   OR j->>'state' IS DISTINCT FROM 'pending_verification'
   OR NEW.payload->>'source_digest' IS DISTINCT FROM g.source_digest
   OR NEW.payload->>'configuration_digest' IS DISTINCT FROM g.configuration_digest
   OR jsonb_typeof(NEW.payload->'quotes') IS DISTINCT FROM 'array'
   OR jsonb_array_length(NEW.payload->'quotes') NOT BETWEEN 1 AND 400
   OR jsonb_typeof(NEW.payload->'measurements') IS DISTINCT FROM 'array'
   OR jsonb_typeof(NEW.payload->'fidelity') IS DISTINCT FROM 'array'
   OR jsonb_typeof(NEW.payload->'mapped_sources') IS DISTINCT FROM 'array'
   OR jsonb_typeof(NEW.payload->'provider_completions') IS DISTINCT FROM 'array'
   OR jsonb_array_length(NEW.payload->'provider_completions') NOT BETWEEN 1 AND 100 THEN
   RAISE EXCEPTION 'invalid source validation parent'; END IF;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.payload->'quotes') AS evidence(value)
    WHERE NOT EXISTS(SELECT 1 FROM platform_content.source WHERE id=(evidence.value->>'source_id')::uuid
      AND asset_id=g.asset_id AND revision=g.source_revision))
   OR (SELECT count(DISTINCT evidence.value->>'id') FROM jsonb_array_elements(NEW.payload->'quotes') AS evidence(value))
      <>jsonb_array_length(NEW.payload->'quotes')
   OR (SELECT count(DISTINCT evidence.value->>'id') FROM jsonb_array_elements(NEW.payload->'provider_completions') AS evidence(value))
      <>jsonb_array_length(NEW.payload->'provider_completions') THEN
   RAISE EXCEPTION 'duplicate or foreign source evidence'; END IF;
 SELECT count(*) INTO expected FROM platform_content.source WHERE asset_id=g.asset_id AND revision=g.source_revision;
 IF jsonb_array_length(NEW.payload->'measurements')<>expected
   OR jsonb_array_length(NEW.payload->'fidelity')<>expected
   OR (SELECT count(DISTINCT value->>'source_id') FROM jsonb_array_elements(NEW.payload->'fidelity'))<>expected
   OR jsonb_array_length(NEW.payload->'mapped_sources')<>(SELECT count(*) FROM jsonb_array_elements(NEW.payload->'fidelity') WHERE value->>'kind'='mapped_markdown')
   OR (SELECT count(DISTINCT value->>'source_id') FROM jsonb_array_elements(NEW.payload->'mapped_sources'))<>jsonb_array_length(NEW.payload->'mapped_sources') THEN
   RAISE EXCEPTION 'incomplete measured source fidelity'; END IF;
 FOR s IN SELECT * FROM platform_content.source WHERE asset_id=g.asset_id AND revision=g.source_revision LOOP
   SELECT * INTO STRICT f FROM platform_content.file WHERE id=s.file_id;
   SELECT value INTO STRICT item FROM jsonb_array_elements(NEW.payload->'measurements') WHERE value->>'source_id'=s.id::text;
   IF item->>'file_id' IS DISTINCT FROM f.id::text OR item->>'sha256' IS DISTINCT FROM f.sha256
     OR item->>'media_type' IS DISTINCT FROM f.media_type OR f.disabled OR f.environment<>'TEST'
     OR item->>'readback_digest' IS NULL OR item->>'readback_digest' !~ '^[0-9a-f]{64}$'
     OR item->>'comparison_digest' IS NULL OR item->>'comparison_digest' !~ '^[0-9a-f]{64}$' THEN
      RAISE EXCEPTION 'invalid measured source'; END IF;
   SELECT value INTO STRICT fid FROM jsonb_array_elements(NEW.payload->'fidelity') WHERE value->>'source_id'=s.id::text;
   IF fid->>'kind'='exact_bytes' THEN
     IF fid - ARRAY['source_id','kind']<>'{}'::jsonb THEN RAISE EXCEPTION 'invalid exact fidelity'; END IF;
   ELSIF fid->>'kind'='mapped_markdown' THEN
     IF fid - ARRAY['source_id','kind','policy','mapping_digest','original_bytes','extracted_bytes']<>'{}'::jsonb
       OR fid->>'policy' IS DISTINCT FROM 'rc2-md-heading-paragraph-map/1'
       OR fid->>'mapping_digest' IS NULL OR fid->>'mapping_digest' !~ '^[0-9a-f]{64}$'
       OR jsonb_typeof(fid->'original_bytes') IS DISTINCT FROM 'number'
       OR jsonb_typeof(fid->'extracted_bytes') IS DISTINCT FROM 'number'
       OR (fid->>'original_bytes')::integer IS DISTINCT FROM f.byte_length
       OR f.byte_length NOT BETWEEN 1 AND 512 OR f.media_type<>'text/markdown'
       OR (fid->>'extracted_bytes')::integer NOT BETWEEN 1 AND 511
       OR f.byte_length-(fid->>'extracted_bytes')::integer NOT IN (1,2)
       OR item->>'chunk_count' IS DISTINCT FROM '1' THEN RAISE EXCEPTION 'invalid mapped fidelity'; END IF;
     SELECT value INTO STRICT declared FROM jsonb_array_elements(NEW.payload->'mapped_sources') WHERE value->>'source_id'=s.id::text;
     IF declared - ARRAY['source_id','file_id','mapping']<>'{}'::jsonb
       OR declared->>'file_id' IS DISTINCT FROM f.id::text
       OR declared#>>'{mapping,source_sha256}' IS DISTINCT FROM f.sha256
       OR declared#>'{mapping,source_bytes}' IS DISTINCT FROM fid->'original_bytes'
       OR declared#>'{mapping,extracted_bytes}' IS DISTINCT FROM fid->'extracted_bytes'
       OR declared#>>'{mapping,policy}' IS DISTINCT FROM fid->>'policy' THEN
       RAISE EXCEPTION 'mapped source declaration mismatch'; END IF;
   ELSE RAISE EXCEPTION 'unsupported source fidelity'; END IF;
   total:=0; expected:=0;
   FOR q IN SELECT value FROM jsonb_array_elements(NEW.payload->'quotes') WHERE value->>'source_id'=s.id::text LOOP
     IF q->>'file_id' IS DISTINCT FROM f.id::text OR q->>'sha256' IS DISTINCT FROM f.sha256
       OR (q->>'start_byte')::integer IS DISTINCT FROM total OR q->>'text' IS NULL
       OR length(q->>'text') NOT BETWEEN 1 AND 16000 OR q->>'id' IS NULL OR q->>'id' !~ '^[0-9a-f]{64}$'
       OR (q->>'end_byte')::integer IS DISTINCT FROM total+octet_length(convert_to(q->>'text','UTF8'))
       OR substring(f.content FROM total+1 FOR octet_length(convert_to(q->>'text','UTF8'))) IS DISTINCT FROM convert_to(q->>'text','UTF8') THEN
       RAISE EXCEPTION 'source quote mismatch'; END IF;
     total:=(q->>'end_byte')::integer; expected:=expected+1;
   END LOOP;
   IF total<>f.byte_length OR expected IS DISTINCT FROM (item->>'chunk_count')::integer OR expected NOT BETWEEN 1 AND 20 THEN
     RAISE EXCEPTION 'incomplete source partition'; END IF;
 END LOOP;
 SELECT ad.payload INTO STRICT a FROM platform_content_provider.admission ad
   WHERE ad.payload#>>'{context,generation_id}'=NEW.generation_id::text
     AND ad.payload#>>'{context,actor_id}'=NEW.actor_id::text
     AND ad.payload#>>'{context,attempt_id}'=NEW.attempt_id::text
     AND ad.payload#>>'{context,fence}'=NEW.fence::text
     AND ad.payload#>>'{context,purpose}'='document_embedding';
 IF jsonb_array_length(NEW.payload->'mapped_sources')>0 THEN
   IF to_regclass('platform_content_provider.g_manifest') IS NULL THEN RAISE EXCEPTION 'mapped manifest unavailable'; END IF;
   EXECUTE 'SELECT payload FROM platform_content_provider.g_manifest WHERE platform_content_provider.g_ref(payload)=$1'
     INTO STRICT manifest USING a->'source_manifest';
   IF manifest->>'profile' IS DISTINCT FROM 'rc2-source-manifest/2'
     OR manifest->'mapped_sources' IS DISTINCT FROM NEW.payload->'mapped_sources' THEN
     RAISE EXCEPTION 'mapped declaration was not retained before dispatch'; END IF;
   FOR fid IN SELECT value FROM jsonb_array_elements(NEW.payload->'fidelity') WHERE value->>'kind'='mapped_markdown' LOOP
     SELECT value INTO STRICT declared FROM jsonb_array_elements(NEW.payload->'mapped_sources') WHERE value->>'source_id'=fid->>'source_id';
     EXECUTE 'SELECT platform_content_provider.g_digest($1)' INTO mapping_sha USING declared->'mapping';
     IF mapping_sha IS DISTINCT FROM fid->>'mapping_digest' THEN RAISE EXCEPTION 'mapped digest mismatch'; END IF;
   END LOOP;
 ELSIF to_regclass('platform_content_provider.g_manifest') IS NOT NULL THEN
   EXECUTE 'SELECT payload FROM platform_content_provider.g_manifest WHERE platform_content_provider.g_ref(payload)=$1'
     INTO manifest USING a->'source_manifest';
   IF manifest->>'profile'='rc2-source-manifest/2' AND jsonb_array_length(manifest->'mapped_sources')>0 THEN
     RAISE EXCEPTION 'mapped manifest cannot become exact fidelity'; END IF;
 END IF;
 IF jsonb_array_length(a->'envelopes')<>jsonb_array_length(NEW.payload->'provider_completions')
   OR EXISTS(SELECT 1 FROM platform_content_provider.reservation r
     LEFT JOIN platform_content_provider.completion pc ON pc.reservation_id=r.id
     WHERE r.admission_id=(a->>'id')::uuid AND
       (pc.disposition IS DISTINCT FROM 'succeeded' OR NOT EXISTS(
        SELECT 1 FROM jsonb_array_elements(NEW.payload->'provider_completions') p
        WHERE p->>'id'=r.id::text))) THEN RAISE EXCEPTION 'incomplete provider evidence'; END IF;
 FOR proof IN SELECT value FROM jsonb_array_elements(NEW.payload->'provider_completions') LOOP
   IF proof->>'revision' IS DISTINCT FROM '1' OR proof->>'sha256' IS NULL
     OR proof->>'sha256' !~ '^[0-9a-f]{64}$' THEN RAISE EXCEPTION 'invalid provider reference'; END IF;
   SELECT ad.payload INTO STRICT a FROM platform_content_provider.completion pc
    JOIN platform_content_provider.reservation r ON r.id=pc.reservation_id
    JOIN platform_content_provider.admission ad ON ad.id=r.admission_id
    WHERE pc.reservation_id=(proof->>'id')::uuid AND pc.disposition='succeeded';
   IF a#>>'{context,generation_id}' IS DISTINCT FROM NEW.generation_id::text
    OR a#>>'{context,actor_id}' IS DISTINCT FROM NEW.actor_id::text
    OR a#>>'{context,attempt_id}' IS DISTINCT FROM NEW.attempt_id::text
    OR a#>>'{context,fence}' IS DISTINCT FROM NEW.fence::text
    OR a#>>'{context,purpose}' IS DISTINCT FROM 'document_embedding' THEN RAISE EXCEPTION 'foreign provider completion'; END IF;
 END LOOP;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_source_validation BEFORE INSERT ON platform_content.live_source_validation
 FOR EACH ROW EXECUTE FUNCTION platform_content.guard_g_source_validation();
CREATE FUNCTION platform_content.guard_g_report() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c platform_content.live_publication_command; g platform_content.configured_generation;
 v platform_content.live_source_validation; b platform_business.drafts; item jsonb; selected jsonb;
BEGIN
 SELECT * INTO STRICT c FROM platform_content.live_publication_command WHERE id=NEW.command_id;
 SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
 SELECT * INTO STRICT v FROM platform_content.live_source_validation WHERE id=NEW.validation_id;
 SELECT * INTO STRICT b FROM platform_business.drafts WHERE business_id=NEW.business_id;
 IF c.operation<>'prepare_publication' OR c.asset_id<>NEW.asset_id OR c.generation_id<>NEW.generation_id
  OR c.actor_id<>NEW.actor_id OR c.qualification_id<>NEW.qualification_id
  OR g.asset_id<>NEW.asset_id OR g.source_revision<>NEW.source_revision OR b.revision<>NEW.business_revision
  OR (c.payload#>>'{body,business_id}')::uuid IS DISTINCT FROM NEW.business_id
  OR (c.payload#>>'{body,business_revision}')::integer IS DISTINCT FROM NEW.business_revision
  OR NEW.payload#>>'{report,source_digest}' IS DISTINCT FROM g.source_digest
  OR NEW.payload->>'configuration_digest' IS DISTINCT FROM g.configuration_digest
  OR NEW.payload#>'{report,quotes}' IS DISTINCT FROM v.payload->'quotes'
  OR NEW.payload#>'{report,fidelity}' IS DISTINCT FROM v.payload->'fidelity'
  OR NEW.payload->'measurements' IS DISTINCT FROM v.payload->'measurements'
  OR NEW.payload->'provider_completions' IS DISTINCT FROM v.payload->'provider_completions'
  OR NEW.payload->>'mapping_digest' IS DISTINCT FROM v.payload->>'mapping_digest'
  OR jsonb_typeof(NEW.payload#>'{report,requirements}') IS DISTINCT FROM 'array'
  OR jsonb_array_length(NEW.payload#>'{report,requirements}') NOT BETWEEN 1 AND 300
  OR (SELECT count(DISTINCT value->>'id') FROM jsonb_array_elements(NEW.payload#>'{report,requirements}'))<>jsonb_array_length(NEW.payload#>'{report,requirements}')
  OR jsonb_array_length(NEW.payload#>'{report,requirements}') IS DISTINCT FROM jsonb_array_length(c.payload#>'{body,requirement_ids}') THEN
  RAISE EXCEPTION 'invalid publication report'; END IF;
 FOR item IN SELECT value FROM jsonb_array_elements(NEW.payload#>'{report,requirements}') LOOP
  SELECT value INTO STRICT selected FROM jsonb_array_elements(b.blueprint->'requirements')
   WHERE value->>'id'=item->>'id' AND value->>'kind'='knowledge_asset' AND value->'confirmed'='true'::jsonb;
  IF item->>'description' IS DISTINCT FROM selected->>'description'
    OR NOT c.payload#>'{body,requirement_ids}' @> jsonb_build_array(item->>'id') THEN
    RAISE EXCEPTION 'unconfirmed or changed business requirement'; END IF;
 END LOOP;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_report BEFORE INSERT ON platform_content.live_validation_report
 FOR EACH ROW EXECUTE FUNCTION platform_content.guard_g_report();
CREATE FUNCTION platform_content.guard_g_acceptance() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r platform_content.live_validation_report; c platform_content.live_publication_command;
 p platform_content.live_publication; b platform_business.drafts; item jsonb; q jsonb; expected jsonb;
BEGIN
 SELECT * INTO STRICT r FROM platform_content.live_validation_report WHERE id=NEW.report_id;
 SELECT * INTO STRICT c FROM platform_content.live_publication_command WHERE id=NEW.command_id;
 SELECT * INTO STRICT p FROM platform_content.live_publication WHERE id=NEW.publication_id;
 SELECT * INTO STRICT b FROM platform_business.drafts WHERE business_id=r.business_id;
 SELECT jsonb_agg(value->'description') INTO expected FROM jsonb_array_elements(r.payload#>'{report,requirements}');
 IF c.operation<>'publish' OR c.actor_id<>NEW.actor_id OR r.actor_id<>NEW.actor_id OR p.actor_id<>NEW.actor_id
   OR c.asset_id<>r.asset_id OR c.generation_id<>r.generation_id OR p.generation_id<>r.generation_id
   OR p.command_key<>c.command_key OR b.revision<>r.business_revision
   OR c.payload#>>'{body,report_id}' IS DISTINCT FROM r.id::text
   OR c.payload#>>'{body,report_digest}' IS DISTINCT FROM r.digest
   OR NEW.payload->'confirmations' IS DISTINCT FROM c.payload#>'{body,confirmations}'
   OR NEW.coverage IS DISTINCT FROM expected
   OR p.payload#>>'{validation,coverage,id}' IS DISTINCT FROM r.id::text
   OR p.payload#>>'{validation,coverage,sha256}' IS DISTINCT FROM r.digest
   OR p.payload#>>'{validation,human_acceptance,id}' IS DISTINCT FROM NEW.id::text
   OR p.payload#>>'{validation,human_acceptance,sha256}' IS DISTINCT FROM NEW.digest
   OR jsonb_typeof(NEW.payload->'confirmations') IS DISTINCT FROM 'array'
   OR jsonb_array_length(NEW.payload->'confirmations') IS DISTINCT FROM jsonb_array_length(r.payload#>'{report,requirements}') THEN
   RAISE EXCEPTION 'invalid coverage acceptance'; END IF;
 FOR item IN SELECT value FROM jsonb_array_elements(r.payload#>'{report,requirements}') LOOP
   SELECT value INTO STRICT q FROM jsonb_array_elements(NEW.payload->'confirmations') WHERE value->>'requirement_id'=item->>'id';
   IF q->'confirmed' IS DISTINCT FROM 'true'::jsonb OR jsonb_typeof(q->'quote_ids') IS DISTINCT FROM 'array'
     OR jsonb_array_length(q->'quote_ids') NOT BETWEEN 1 AND 20
     OR (SELECT count(DISTINCT value) FROM jsonb_array_elements(q->'quote_ids')) <> jsonb_array_length(q->'quote_ids')
     OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(q->'quote_ids') ids WHERE NOT EXISTS(
       SELECT 1 FROM jsonb_array_elements(r.payload#>'{report,quotes}') quotes WHERE quotes->>'id'=ids)) THEN
     RAISE EXCEPTION 'exact quote confirmation required'; END IF;
 END LOOP;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_acceptance BEFORE INSERT ON platform_content.live_coverage_acceptance
 FOR EACH ROW EXECUTE FUNCTION platform_content.guard_g_acceptance();
CREATE FUNCTION platform_content.guard_g_release_atomic() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM platform_content.live_validation_report WHERE id=(NEW.payload#>>'{validation,coverage,id}')::uuid)
   AND NOT EXISTS(SELECT 1 FROM platform_content.live_coverage_acceptance WHERE publication_id=NEW.id) THEN
   RAISE EXCEPTION 'publication requires atomic coverage acceptance'; END IF;
 RETURN NEW;
END $$;
CREATE CONSTRAINT TRIGGER guard_g_release_atomic AFTER INSERT ON platform_content.live_publication
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_content.guard_g_release_atomic();
CREATE FUNCTION platform_content.guard_g_command_result() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c platform_content.live_publication_command; r platform_content.live_validation_report; a platform_content.live_coverage_acceptance; j jsonb; x platform_content.live_completion;
BEGIN
 SELECT * INTO STRICT c FROM platform_content.live_publication_command WHERE id=NEW.command_id;
 IF NEW.payload->>'schema_version' IS DISTINCT FROM 'content-live/2'
  OR (NEW.payload->>'id')::uuid IS DISTINCT FROM c.id OR (NEW.payload->>'asset_id')::uuid IS DISTINCT FROM c.asset_id
  OR (NEW.payload->>'generation_id')::uuid IS DISTINCT FROM c.generation_id
  OR NEW.payload->>'operation' IS DISTINCT FROM c.operation
  OR (NEW.payload->>'idempotency_key')::uuid IS DISTINCT FROM c.command_key
  OR NEW.payload->>'status' IS NULL OR NEW.payload->>'status' NOT IN ('completed','blocked','pending_verification') THEN
  RAISE EXCEPTION 'invalid publication command result'; END IF;
 IF NEW.payload->>'status'='completed' THEN
  IF NEW.payload->'diagnostic_code' IS DISTINCT FROM 'null'::jsonb THEN RAISE EXCEPTION 'success diagnostic forbidden'; END IF;
  IF c.operation='prepare_publication' THEN
   SELECT * INTO STRICT r FROM platform_content.live_validation_report WHERE command_id=c.id;
   IF NEW.payload#>'{result,report}' IS DISTINCT FROM r.payload->'report' THEN RAISE EXCEPTION 'report result mismatch'; END IF;
  ELSIF c.operation='publish' THEN
   SELECT * INTO STRICT a FROM platform_content.live_coverage_acceptance WHERE command_id=c.id;
   IF NEW.payload#>>'{result,publication,id}' IS DISTINCT FROM a.publication_id::text
     OR NEW.payload#>>'{result,publication,report_id}' IS DISTINCT FROM a.report_id::text
     OR NEW.payload#>>'{result,publication,report_digest}' IS DISTINCT FROM a.report_digest THEN RAISE EXCEPTION 'publication result mismatch'; END IF;
  ELSE
   SELECT pj.state INTO STRICT j FROM platform_content.processing_target t
     JOIN platform_content.processing_journal pj ON pj.intent_id=t.id
     WHERE t.configured_generation_id=c.generation_id ORDER BY pj.state_revision DESC LIMIT 1;
   IF NEW.payload#>>'{result,processing,generation_id}' IS DISTINCT FROM c.generation_id::text
     OR NEW.payload#>>'{result,processing,processing_state}' IS DISTINCT FROM j->>'state'
     OR j->>'state' NOT IN ('pending_verification','complete') THEN
     RAISE EXCEPTION 'processing result mismatch'; END IF;
   IF c.operation='process' THEN
    IF j->>'state'<>'pending_verification'
      OR NEW.payload#>'{result,processing,completion_id}' IS DISTINCT FROM 'null'::jsonb
      OR NOT EXISTS(SELECT 1 FROM platform_content.live_operation op
        JOIN platform_content.live_operation_result rr ON rr.operation_id=op.id
        WHERE op.generation_id=c.generation_id AND op.kind='parse_documents'
          AND op.actor_id=c.actor_id AND op.qualification_id=c.qualification_id
          AND op.attempt_id=(j->>'attempt_id')::uuid AND op.fence=(j->>'fence')::uuid
          AND rr.disposition='acknowledged') THEN RAISE EXCEPTION 'parse acknowledgement required'; END IF;
   ELSE
    SELECT * INTO STRICT x FROM platform_content.live_completion WHERE generation_id=c.generation_id;
    IF j->>'state'<>'complete' OR NEW.payload#>>'{result,processing,completion_id}' IS DISTINCT FROM x.id::text
      OR x.actor_id<>c.actor_id THEN RAISE EXCEPTION 'verified completion required'; END IF;
   END IF;
  END IF;
 ELSIF NEW.payload->'result' IS DISTINCT FROM 'null'::jsonb OR NEW.payload->>'diagnostic_code' IS NULL
   OR NEW.payload->>'diagnostic_code' NOT IN ('live_execution_unavailable','live_authority_changed','live_evidence_changed','live_response_unverified','live_publication_conflict','live_dispatch_unknown') THEN
   RAISE EXCEPTION 'invalid failure result'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_g_command_result BEFORE INSERT ON platform_content.live_publication_result
 FOR EACH ROW EXECUTE FUNCTION platform_content.guard_g_command_result();
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['live_source_validation','live_publication_command','live_publication_claim','live_validation_report','live_coverage_acceptance','live_publication_result'] LOOP
  EXECUTE format('CREATE TRIGGER immutable_%I BEFORE UPDATE OR DELETE ON platform_content.%I FOR EACH ROW EXECUTE FUNCTION platform_content.immutable()',t,t);
 END LOOP;
END $$;
