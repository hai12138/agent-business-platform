-- Release center storage (CR-RELEASE-CENTER-COMPLETION). Installed by hand on the reference installation from docs/proposals/release-center-v1.up.sql; brought into the ordered chain for fresh installs (existing installations backfill the ledger).
-- No grants, old-row updates, existing migration rewrites, subscriptions or activation.
CREATE SCHEMA platform_release;
CREATE TABLE platform_release.candidate (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    configuration_id uuid NOT NULL,
    configuration_revision bigint NOT NULL,
    availability_revision bigint NOT NULL,
    content_hash text NOT NULL CHECK (content_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    FOREIGN KEY (configuration_id,configuration_revision)
        REFERENCES platform_agent.runtime_configuration_revisions(configuration_id,revision) ON DELETE RESTRICT,
    FOREIGN KEY (configuration_id,availability_revision)
        REFERENCES platform_agent.runtime_availability_revisions(configuration_id,revision) ON DELETE RESTRICT,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'owner_id')::uuid=owner_id
        AND payload->>'environment'=environment AND payload->>'content_hash'=content_hash) IS TRUE)
);
CREATE TABLE platform_release.preflight (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL REFERENCES platform_release.candidate(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND jsonb_typeof(payload->'checks')='array' AND jsonb_array_length(payload->'checks')>0) IS TRUE)
);
CREATE TABLE platform_release.deployment (
    id uuid PRIMARY KEY,
    candidate_id uuid NOT NULL REFERENCES platform_release.candidate(id) ON DELETE RESTRICT,
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    agent_version_id uuid NOT NULL REFERENCES platform_agent.versions(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    state text NOT NULL CHECK (state IN ('active','paused','disabled')),
    payload jsonb NOT NULL,
    CHECK (((payload->>'id')::uuid=id AND (payload->>'candidate_id')::uuid=candidate_id
        AND (payload->>'agent_id')::uuid=agent_id AND (payload->>'agent_version_id')::uuid=agent_version_id
        AND payload->>'environment'=environment AND (payload->>'owner_id')::uuid=owner_id
        AND (payload->>'revision')::bigint=revision AND payload->>'state'=state) IS TRUE)
);
CREATE TABLE platform_release.deployment_revision (
    id uuid NOT NULL REFERENCES platform_release.deployment(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    payload jsonb NOT NULL,
    PRIMARY KEY(id,revision),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'revision')::bigint=revision) IS TRUE)
);
ALTER TABLE platform_release.deployment ADD CONSTRAINT deployment_current_revision
    FOREIGN KEY (id,revision) REFERENCES platform_release.deployment_revision(id,revision)
    DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE platform_release.channel (
    id uuid PRIMARY KEY,
    agent_id uuid NOT NULL REFERENCES platform_agent.agents(id) ON DELETE RESTRICT,
    environment text NOT NULL CHECK (environment IN ('TEST','PROD')),
    kind text NOT NULL CHECK (kind IN ('web','h5','wecom','feishu','api')),
    owner_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    deployment_id uuid REFERENCES platform_release.deployment(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    UNIQUE(agent_id,environment,kind),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'agent_id')::uuid=agent_id
        AND payload->>'environment'=environment AND payload#>>'{configuration,settings,kind}'=kind
        AND (payload->>'owner_id')::uuid=owner_id AND (payload->>'revision')::bigint=revision
        AND (payload->>'deployment_id')::uuid IS NOT DISTINCT FROM deployment_id
        AND jsonb_typeof(payload#>'{configuration,audience_user_ids}')='array') IS TRUE)
);
CREATE TABLE platform_release.channel_revision (
    id uuid NOT NULL REFERENCES platform_release.channel(id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision>0),
    deployment_id uuid REFERENCES platform_release.deployment(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL,
    PRIMARY KEY(id,revision),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'revision')::bigint=revision
        AND (payload->>'deployment_id')::uuid IS NOT DISTINCT FROM deployment_id) IS TRUE)
);
ALTER TABLE platform_release.channel ADD CONSTRAINT channel_current_revision
    FOREIGN KEY (id,revision) REFERENCES platform_release.channel_revision(id,revision)
    DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE platform_release.receipt (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    operation text NOT NULL CHECK (operation IN ('capture','preflight','promote','pause','resume',
        'disable','rollback','channel_create','channel_update','channel_verify','channel_bind')),
    command_key uuid NOT NULL,
    resource_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision>0),
    result_id uuid NOT NULL,
    request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
    payload jsonb NOT NULL,
    UNIQUE(actor_id,operation,command_key),
    CHECK (((payload->>'id')::uuid=id AND (payload->>'actor_id')::uuid=actor_id
        AND payload->>'operation'=operation AND (payload->>'key')::uuid=command_key
        AND (payload->>'resource_id')::uuid=resource_id AND (payload->>'revision')::bigint=revision
        AND (payload->>'result_id')::uuid=result_id AND payload->>'request_hash'=request_hash
        AND jsonb_typeof(payload->'authority')='array' AND jsonb_array_length(payload->'authority')>0) IS TRUE)
);
CREATE TABLE platform_release.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    receipt_id uuid NOT NULL UNIQUE REFERENCES platform_release.receipt(id) ON DELETE RESTRICT,
    payload jsonb NOT NULL
);
CREATE FUNCTION platform_release.immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'release history immutable' USING ERRCODE='23514'; END $$;
CREATE FUNCTION platform_release.candidate_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v record; c record; a record; BEGIN
    SELECT payload,hash INTO v FROM platform_agent.versions WHERE id=NEW.agent_version_id;
    SELECT payload INTO c FROM platform_agent.runtime_configuration_revisions
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.configuration_revision;
    SELECT payload INTO a FROM platform_agent.runtime_availability_revisions
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.availability_revision;
    IF v.payload IS NULL OR c.payload IS NULL OR a.payload IS NULL
       OR NEW.payload#>'{source,version}' IS DISTINCT FROM v.payload
       OR NEW.payload#>'{source,configuration}' IS DISTINCT FROM c.payload
       OR NEW.payload#>'{source,availability}' IS DISTINCT FROM a.payload
       OR NEW.content_hash IS DISTINCT FROM v.hash
       OR c.payload->>'agent_version_id' IS DISTINCT FROM NEW.agent_version_id::text
       OR a.payload->>'configuration_digest' IS DISTINCT FROM c.payload->>'digest'
       OR (a.payload->>'enabled')::boolean IS NOT TRUE THEN
        RAISE EXCEPTION 'release source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER candidate_source BEFORE INSERT ON platform_release.candidate
    FOR EACH ROW EXECUTE FUNCTION platform_release.candidate_guard();
CREATE FUNCTION platform_release.head_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c record; d record; BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.revision<>1 THEN RAISE EXCEPTION 'initial revision required' USING ERRCODE='23514'; END IF;
    ELSE
        IF NEW.id<>OLD.id OR NEW.agent_id<>OLD.agent_id OR NEW.environment<>OLD.environment
            OR NEW.owner_id<>OLD.owner_id OR NEW.revision<>OLD.revision+1
            OR NEW.payload->>'created_at' IS DISTINCT FROM OLD.payload->>'created_at' THEN
            RAISE EXCEPTION 'release identity or revision changed' USING ERRCODE='23514';
        END IF;
    END IF;
    IF TG_TABLE_NAME='deployment' THEN
        SELECT * INTO c FROM platform_release.candidate WHERE id=NEW.candidate_id;
        IF c.id IS NULL OR c.environment<>NEW.environment OR c.agent_version_id<>NEW.agent_version_id
            OR c.payload#>>'{source,version,agent_id}'<>NEW.agent_id::text
            OR NEW.payload->>'content_hash' IS DISTINCT FROM c.content_hash THEN
            RAISE EXCEPTION 'deployment source mismatch' USING ERRCODE='23514';
        END IF;
        IF TG_OP='INSERT' THEN
            IF NEW.state<>'active' THEN RAISE EXCEPTION 'initial state' USING ERRCODE='23514'; END IF;
        ELSIF OLD.state='disabled' OR NEW.candidate_id<>OLD.candidate_id
            OR (NEW.payload-ARRAY['revision','state','changed_at']) IS DISTINCT FROM
               (OLD.payload-ARRAY['revision','state','changed_at']) THEN
            RAISE EXCEPTION 'immutable deployment changed' USING ERRCODE='23514';
        END IF;
    ELSE
        IF TG_OP='UPDATE' AND NEW.kind<>OLD.kind THEN
            RAISE EXCEPTION 'channel kind immutable' USING ERRCODE='23514';
        END IF;
        IF NEW.deployment_id IS NOT NULL THEN
            SELECT * INTO d FROM platform_release.deployment WHERE id=NEW.deployment_id;
            IF d.id IS NULL OR d.agent_id<>NEW.agent_id OR d.environment<>NEW.environment THEN
                RAISE EXCEPTION 'channel target mismatch' USING ERRCODE='23514';
            END IF;
        END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER deployment_guard BEFORE INSERT OR UPDATE ON platform_release.deployment
    FOR EACH ROW EXECUTE FUNCTION platform_release.head_guard();
CREATE TRIGGER channel_guard BEFORE INSERT OR UPDATE ON platform_release.channel
    FOR EACH ROW EXECUTE FUNCTION platform_release.head_guard();
CREATE FUNCTION platform_release.journal_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r record; parent jsonb; BEGIN
    IF TG_TABLE_NAME='candidate' THEN
        SELECT * INTO r FROM platform_release.receipt WHERE operation='capture' AND result_id=NEW.id;
    ELSIF TG_TABLE_NAME='preflight' THEN
        SELECT * INTO r FROM platform_release.receipt WHERE operation='preflight' AND result_id=NEW.id;
        IF NEW.payload->>'content_hash' IS DISTINCT FROM
            (SELECT content_hash FROM platform_release.candidate WHERE id=NEW.candidate_id) THEN
            RAISE EXCEPTION 'preflight source mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF TG_TABLE_NAME='deployment_revision' THEN
        SELECT * INTO r FROM platform_release.receipt WHERE resource_id=NEW.id AND revision=NEW.revision
            AND operation IN ('promote','pause','resume','disable');
        SELECT payload INTO parent FROM platform_release.deployment WHERE id=NEW.id;
    ELSE
        SELECT * INTO r FROM platform_release.receipt WHERE resource_id=NEW.id AND revision=NEW.revision
            AND operation IN ('channel_create','channel_update','channel_verify','channel_bind','rollback');
        SELECT payload INTO parent FROM platform_release.channel WHERE id=NEW.id;
    END IF;
    IF r.id IS NULL THEN
        RAISE EXCEPTION 'release receipt missing' USING ERRCODE='23514';
    END IF;
    IF TG_TABLE_NAME IN ('deployment_revision','channel_revision') THEN
      IF (parent->>'revision')::bigint=NEW.revision AND parent IS DISTINCT FROM NEW.payload THEN
        RAISE EXCEPTION 'release journal missing or inconsistent' USING ERRCODE='23514';
      END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION platform_release.receipt_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE event jsonb; result jsonb; BEGIN
    IF NEW.operation='capture' THEN
        SELECT payload INTO result FROM platform_release.candidate WHERE id=NEW.result_id
            AND id=NEW.resource_id AND owner_id=NEW.actor_id AND NEW.revision=1;
    ELSIF NEW.operation='preflight' THEN
        SELECT payload INTO result FROM platform_release.preflight WHERE id=NEW.result_id
            AND candidate_id=NEW.resource_id AND NEW.revision=1;
    ELSIF NEW.operation IN ('promote','pause','resume','disable') THEN
        SELECT payload INTO result FROM platform_release.deployment_revision
            WHERE id=NEW.resource_id AND id=NEW.result_id AND revision=NEW.revision;
    ELSE
        SELECT payload INTO result FROM platform_release.channel_revision
            WHERE id=NEW.resource_id AND id=NEW.result_id AND revision=NEW.revision;
    END IF;
    IF result IS NULL THEN
        RAISE EXCEPTION 'release result required' USING ERRCODE='23514';
    END IF;
    SELECT payload INTO event FROM platform_release.outbox WHERE receipt_id=NEW.id;
    IF event IS DISTINCT FROM jsonb_build_object('schema','release-center.v1','id',NEW.id,
        'aggregate_id',NEW.resource_id,'revision',NEW.revision,'operation',NEW.operation,
        'actor_id',NEW.actor_id,'trace_id',NEW.payload->>'trace_id') THEN
        RAISE EXCEPTION 'release outbox required' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE CONSTRAINT TRIGGER receipt_event AFTER INSERT ON platform_release.receipt
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_release.receipt_guard();
DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY['candidate','preflight','deployment_revision','channel_revision'] LOOP
        EXECUTE format('CREATE CONSTRAINT TRIGGER journal_required AFTER INSERT ON platform_release.%I
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_release.journal_guard()',t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['candidate','preflight','deployment_revision','channel_revision','receipt','outbox'] LOOP
        EXECUTE format('CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON platform_release.%I
            FOR EACH ROW EXECUTE FUNCTION platform_release.immutable()',t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['candidate','preflight','deployment','deployment_revision','channel','channel_revision','receipt','outbox'] LOOP
        EXECUTE format('CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_release.%I
            FOR EACH STATEMENT EXECUTE FUNCTION platform_release.immutable()',t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['deployment','channel'] LOOP
        EXECUTE format('CREATE TRIGGER no_delete BEFORE DELETE ON platform_release.%I
            FOR EACH ROW EXECUTE FUNCTION platform_release.immutable()',t);
    END LOOP;
END $$;

CREATE UNIQUE INDEX release_effect_once ON platform_release.receipt(result_id,revision)
    WHERE operation<>'preflight';
CREATE UNIQUE INDEX release_preflight_once ON platform_release.receipt(result_id)
    WHERE operation='preflight';
