-- Stage E3c: an agent's TEST evidence may be 问数 evidence. The tester runs the expected selections
-- of every assembled 问数 model's published version through the published query path; the passing
-- evidence is bound to the agent version and the entry configuration and can stand in for the
-- gateway evidence when the agent has no business capability. Agents with business capabilities
-- keep the gateway evidence (and add the 问数 evidence when they assemble 问数 models).
CREATE TABLE platform_dataqa.agent_test_evidence (
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL REFERENCES platform_agent.runtime_configurations (id),
    configuration_revision bigint NOT NULL CHECK (configuration_revision > 0),
    configuration_digest text NOT NULL CHECK (configuration_digest ~ '^[a-f0-9]{64}$'),
    agent_id uuid NOT NULL,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions (id),
    agent_hash text NOT NULL CHECK (agent_hash ~ '^[a-f0-9]{64}$'),
    actor_id uuid NOT NULL,
    trace_id uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('passed', 'failed')),
    created_at timestamptz NOT NULL,
    integrity_hash text NOT NULL CHECK (integrity_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'
        AND payload->>'integrity_hash' = integrity_hash AND payload->>'state' = state)
);
CREATE INDEX agent_test_evidence_config_idx ON platform_dataqa.agent_test_evidence (configuration_id, created_at DESC);
CREATE TRIGGER agent_test_evidence_immutable BEFORE UPDATE OR DELETE ON platform_dataqa.agent_test_evidence
    FOR EACH ROW EXECUTE FUNCTION platform_dataqa.immutable_ledger();

ALTER TABLE platform_agent.runtime_availability ADD COLUMN dataqa_evidence_id uuid NULL
    REFERENCES platform_dataqa.agent_test_evidence (id);
ALTER TABLE platform_agent.runtime_availability
    ALTER COLUMN claim_id DROP NOT NULL, ALTER COLUMN claim_hash DROP NOT NULL,
    ALTER COLUMN result_id DROP NOT NULL, ALTER COLUMN result_hash DROP NOT NULL,
    ALTER COLUMN model_evidence_hash DROP NOT NULL;
ALTER TABLE platform_agent.runtime_availability_revisions
    ALTER COLUMN claim_id DROP NOT NULL, ALTER COLUMN result_id DROP NOT NULL;

DO $constraints$
DECLARE c record;
BEGIN
    FOR c IN SELECT conrelid::regclass AS tbl, conname FROM pg_constraint
             WHERE contype = 'c'
               AND conrelid IN ('platform_agent.runtime_availability'::regclass,
                                'platform_agent.runtime_availability_revisions'::regclass)
               AND pg_get_constraintdef(oid) LIKE '%payload%claim_id%'
    LOOP
        EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', c.tbl, c.conname);
    END LOOP;
END $constraints$;
ALTER TABLE platform_agent.runtime_availability ADD CONSTRAINT availability_payload_check CHECK (((payload->>'configuration_id')::uuid=configuration_id
    AND (payload->>'configuration_revision')::bigint=configuration_revision
    AND payload->>'configuration_digest'=configuration_digest
    AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
    AND payload->>'agent_hash'=agent_hash
    AND (payload->>'claim_id')::uuid IS NOT DISTINCT FROM claim_id
    AND payload->>'claim_hash' IS NOT DISTINCT FROM claim_hash
    AND (payload->>'result_id')::uuid IS NOT DISTINCT FROM result_id
    AND payload->>'result_hash' IS NOT DISTINCT FROM result_hash
    AND payload->>'model_evidence_hash' IS NOT DISTINCT FROM model_evidence_hash
    AND (payload->>'dataqa_evidence_id')::uuid IS NOT DISTINCT FROM dataqa_evidence_id
    AND (payload->>'enabled')::boolean=enabled AND (payload->>'revision')::bigint=revision
    AND (payload->>'actor_id')::uuid=actor_id AND (payload->>'trace_id')::uuid=trace_id
    AND (payload->>'changed_at')::timestamptz=changed_at
    AND payload->>'integrity_hash'=integrity_hash AND payload->>'environment'='TEST'
    AND jsonb_typeof(payload->'capabilities')='array'
    AND (jsonb_array_length(payload->'capabilities')>0 OR dataqa_evidence_id IS NOT NULL)
    AND ((claim_id IS NOT NULL AND result_id IS NOT NULL
          AND claim_hash IS NOT NULL AND result_hash IS NOT NULL AND model_evidence_hash IS NOT NULL)
         OR (dataqa_evidence_id IS NOT NULL AND claim_id IS NULL AND result_id IS NULL
             AND jsonb_array_length(payload->'capabilities')=0))) IS TRUE);
ALTER TABLE platform_agent.runtime_availability_revisions ADD CONSTRAINT availability_revision_payload_check CHECK (((payload->>'configuration_id')::uuid=configuration_id
    AND (payload->>'revision')::bigint=revision
    AND (payload->>'configuration_revision')::bigint=configuration_revision
    AND (payload->>'claim_id')::uuid IS NOT DISTINCT FROM claim_id
    AND (payload->>'result_id')::uuid IS NOT DISTINCT FROM result_id
    AND (payload->>'actor_id')::uuid=actor_id AND payload->>'integrity_hash'=integrity_hash) IS TRUE);

DO $upgrade$
DECLARE r record; source text; hits integer;
BEGIN
    FOR r IN SELECT * FROM (VALUES
    (1, 'platform_agent.availability_source_guard()',
$b1$    IF NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_configurations configuration
        JOIN platform_agent.runtime_configuration_revisions history$b1$,
$a1$    IF NEW.dataqa_evidence_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM platform_dataqa.agent_test_evidence evidence
        JOIN platform_agent.runtime_configurations configuration ON configuration.id=evidence.configuration_id
        WHERE evidence.id=NEW.dataqa_evidence_id AND evidence.state='passed'
            AND evidence.configuration_id=NEW.configuration_id
            AND evidence.configuration_revision=NEW.configuration_revision
            AND evidence.configuration_digest=NEW.configuration_digest
            AND configuration.revision=NEW.configuration_revision AND configuration.digest=NEW.configuration_digest
            AND evidence.agent_id=NEW.agent_id AND evidence.agent_version_id=NEW.agent_version_id
            AND evidence.agent_hash=NEW.agent_hash
            AND evidence.integrity_hash=NEW.payload->>'dataqa_evidence_hash'
            AND NEW.changed_at>=evidence.created_at
    ) THEN
        RAISE EXCEPTION 'availability evidence source mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.claim_id IS NULL THEN
        RETURN NEW;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM platform_agent.runtime_configurations configuration
        JOIN platform_agent.runtime_configuration_revisions history$a1$)
    ) AS t(n, fn, before, after) ORDER BY n LOOP
        source := pg_get_functiondef(r.fn::regprocedure);
        IF strpos(source, r.after) > 0 THEN CONTINUE; END IF;
        hits := (length(source) - length(replace(source, r.before, ''))) / length(r.before);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'availability guard prerequisite differs: %', r.n;
        END IF;
        EXECUTE replace(source, r.before, r.after);
    END LOOP;
END $upgrade$;
