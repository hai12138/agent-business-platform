-- Stage E1b: the dataset-analysis/1 provider execution profile. Two request tables (one row per
-- bounded model call), the 'dataset_analysis' provider claim source and its guard branches,
-- mirroring 0114 (process_analytics_model). The guard text is extended at four anchors, each of
-- which must match exactly once.
CREATE FUNCTION platform_dataset.immutable_row() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'dataset analysis call evidence is immutable' USING ERRCODE = 'check_violation'; END $$;

CREATE TABLE platform_dataset.analysis_call (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('analyze')),
    dataset_id uuid NOT NULL REFERENCES platform_dataset.datasets (id),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX analysis_call_dataset_idx ON platform_dataset.analysis_call (dataset_id);

CREATE TABLE platform_dataset.analysis_call_result (
    call_id uuid PRIMARY KEY REFERENCES platform_dataset.analysis_call (id),
    error_code text NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER analysis_call_immutable
    BEFORE UPDATE OR DELETE ON platform_dataset.analysis_call
    FOR EACH ROW EXECUTE FUNCTION platform_dataset.immutable_row();
CREATE TRIGGER analysis_call_result_immutable
    BEFORE UPDATE OR DELETE ON platform_dataset.analysis_call_result
    FOR EACH ROW EXECUTE FUNCTION platform_dataset.immutable_row();

-- A failed analysis keeps the model's raw reply and the validation reasons for diagnosis.
ALTER TABLE platform_dataset.dataset_jobs ADD COLUMN raw_output jsonb NULL,
    ADD COLUMN validation_errors jsonb NULL;

DO $claim$
DECLARE definition text;
BEGIN
    SELECT pg_get_constraintdef(c.oid) INTO definition FROM pg_constraint c
    WHERE c.conname = 'claim_source_check'
      AND c.conrelid = 'platform_provider_execution.claim'::regclass;
    IF definition IS NULL OR strpos(definition, '''process_analytics_model''') = 0 THEN
        RAISE EXCEPTION 'dataset analysis claim prerequisite differs';
    END IF;
    ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT claim_source_check;
    EXECUTE 'ALTER TABLE platform_provider_execution.claim ADD CONSTRAINT claim_source_check '
        || replace(definition, '''process_analytics_model''',
                   '''process_analytics_model'', ''dataset_analysis''');
END $claim$;

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_provider_execution.source_guard()',
$b1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1'$b1$,
$a1$        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'dataset-analysis/1'
            AND (NEW.payload->>'business_id' IS NOT NULL OR NEW.attempt_limit<>1
            OR COALESCE(configuration->>'protocol','') NOT IN ('deepseek-chat/1','openai-compatible/1')
            OR configuration->>'allowed_context' IS DISTINCT FROM 'dataset-analysis-context/1') THEN
            RAISE EXCEPTION 'provider admission source mismatch' USING ERRCODE='23514';
        END IF;
        IF configuration->>'execution_profile' IS NOT DISTINCT FROM 'analytics-model/1'$a1$),
    (2, 'platform_provider_execution.source_guard()',
$b2$    IF (NEW.source='process_analytics_model') IS DISTINCT FROM$b2$,
$a2$    IF (NEW.source='dataset_analysis') IS DISTINCT FROM
        (a.payload->'configuration'->>'execution_profile' IS NOT DISTINCT FROM 'dataset-analysis/1') THEN
        RAISE EXCEPTION 'provider workload source mismatch' USING ERRCODE='23514';
    END IF;
    IF (NEW.source='process_analytics_model') IS DISTINCT FROM$a2$),
    (3, 'platform_provider_execution.source_guard()',
$b3$    ELSIF NEW.source='process_analytics_model' THEN$b3$,
$a3$    ELSIF NEW.source='dataset_analysis' THEN
        IF NEW.business_id IS NOT NULL OR NOT EXISTS (
            SELECT FROM platform_dataset.analysis_call g
            JOIN platform_provider_execution.model_approval ma ON ma.registry_id=a.registry_id
            JOIN platform_model_governance.purpose_default d ON d.registry_id=a.registry_id
            WHERE g.id=NEW.source_id AND g.actor_id=NEW.requested_by
            AND NOT EXISTS (SELECT FROM platform_dataset.analysis_call_result x WHERE x.call_id=g.id)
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
$b4$'agent-session-context/1','analytics-model-context/1')$b4$,
$a4$'agent-session-context/1','analytics-model-context/1','dataset-analysis-context/1')$a4$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'dataset analysis guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
