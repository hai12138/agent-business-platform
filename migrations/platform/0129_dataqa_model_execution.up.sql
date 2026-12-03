-- Stage E3b: model-call channel `dataqa-model/1` (source `dataqa_model`) for 问数 models: AI drafts
-- and accuracy-test choices. A dedicated channel because the analytics-model profile pins the
-- tool name query_process_metrics and links calls to process evaluation runs. Also the draft
-- request and accuracy-test run tables. Guard patches use exact anchors that must match once.
CREATE TABLE platform_dataqa.draft_request (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    revision integer NOT NULL CHECK (revision >= 1),
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed')),
    requested_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz NULL,
    finished_at timestamptz NULL,
    result jsonb NULL,
    raw_output jsonb NULL,
    validation_errors jsonb NULL,
    error_code text NULL
);
CREATE UNIQUE INDEX draft_request_open_idx ON platform_dataqa.draft_request (business_id)
    WHERE state IN ('queued', 'running');

CREATE TABLE platform_dataqa.evaluation_run (
    id uuid PRIMARY KEY,
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    version_id uuid NOT NULL REFERENCES platform_business.versions (id),
    state text NOT NULL CHECK (state IN ('queued', 'running', 'completed', 'failed')),
    requested_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz NULL,
    finished_at timestamptz NULL,
    selection_accuracy double precision NULL,
    numeric_ok boolean NULL,
    permission_ok boolean NULL,
    permission_detail jsonb NULL,
    model jsonb NULL,
    error_code text NULL
);
CREATE UNIQUE INDEX evaluation_run_open_idx ON platform_dataqa.evaluation_run (business_id)
    WHERE state IN ('queued', 'running');
CREATE INDEX evaluation_run_version_idx ON platform_dataqa.evaluation_run (version_id, created_at DESC);

CREATE TABLE platform_dataqa.evaluation_case (
    run_id uuid NOT NULL REFERENCES platform_dataqa.evaluation_run (id),
    position integer NOT NULL,
    question text NOT NULL,
    negative boolean NOT NULL,
    selection_ok boolean NOT NULL,
    numeric_ok boolean NULL,
    detail text NOT NULL DEFAULT '',
    chosen jsonb NULL,
    PRIMARY KEY (run_id, position)
);

CREATE TABLE platform_dataqa.model_call (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('choose', 'draft')),
    business_id uuid NOT NULL REFERENCES platform_business.businesses (id),
    run_id uuid NULL REFERENCES platform_dataqa.evaluation_run (id),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE platform_dataqa.model_call_result (
    call_id uuid PRIMARY KEY REFERENCES platform_dataqa.model_call (id),
    error_code text NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER model_call_immutable BEFORE UPDATE OR DELETE ON platform_dataqa.model_call
    FOR EACH ROW EXECUTE FUNCTION platform_dataqa.immutable_ledger();
CREATE TRIGGER model_call_result_immutable BEFORE UPDATE OR DELETE ON platform_dataqa.model_call_result
    FOR EACH ROW EXECUTE FUNCTION platform_dataqa.immutable_ledger();

DO $claim$
DECLARE definition text;
BEGIN
    SELECT pg_get_constraintdef(c.oid) INTO definition FROM pg_constraint c
    WHERE c.conname = 'claim_source_check'
      AND c.conrelid = 'platform_provider_execution.claim'::regclass;
    IF definition IS NULL OR strpos(definition, '''dataset_analysis''') = 0 THEN
        RAISE EXCEPTION 'dataqa model claim prerequisite differs';
    END IF;
    ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
    EXECUTE 'ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check '
        || replace(definition, '''dataset_analysis''', '''dataset_analysis'', ''dataqa_model''');
END $claim$;

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1'$b1$,
$a1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'dataqa-model/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'dataqa-model-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1'$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$    IF (NEW.source='process_analytics_model') IS DISTINCT FROM$b2$,
$a2$    IF (NEW.source='dataqa_model') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'dataqa-model/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='process_analytics_model') IS DISTINCT FROM$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$    ELSIF NEW.source='process_analytics_model' THEN$b3$,
$a3$    ELSIF NEW.source='dataqa_model' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_dataqa.model_call g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_dataqa.model_call_result x WHERE x.call_id=g.id)
            AND d.purpose='business_analysis'
            AND NOT ma.revoked AND ma.valid_until>clock_timestamp()
            AND 'business_analysis'=ANY(ma.purposes)
            AND ma.registry_revision=a.registry_revision
            AND g.payload->'model'->>'registry_id'=a.registry_id::text
            AND g.payload->'model'->>'approved_by'=ma.approved_by::text) THEN
            RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF NEW.source='process_analytics_model' THEN$a3$),
    (4, 'platform_provider_execution.source_guard()',
$b4$'analytics-model-context/1','dataset-analysis-context/1')$b4$,
$a4$'analytics-model-context/1','dataset-analysis-context/1','dataqa-model-context/1')$a4$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'dataqa model guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
