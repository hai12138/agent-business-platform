-- CR-K01-BPP-001/A3: retained command evidence; no grants, backfill or delivery.
CREATE TABLE platform_business_policy.command_receipts (
    command_id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    business_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    policy_id uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('create','revise','enable','disable')),
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    expected_etag bigint NOT NULL CHECK (expected_etag>=0),
    definition_version integer NOT NULL CHECK (definition_version>0),
    head_etag bigint NOT NULL CHECK (head_etag>0 AND head_etag-1=expected_etag),
    enabled boolean NOT NULL,
    success_status integer NOT NULL CHECK (success_status=CASE WHEN operation='create' THEN 201 ELSE 200 END),
    applied_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(applied_at)),
    UNIQUE(actor_id,business_id,idempotency_key),
    UNIQUE(policy_id,head_etag),
    FOREIGN KEY(policy_id,business_id,definition_version)
        REFERENCES platform_business_policy.versions(policy_id,business_id,version) ON DELETE RESTRICT,
    CHECK ((operation='create')=(expected_etag=0)),
    CHECK (operation<>'create' OR (definition_version=1 AND NOT enabled)),
    CHECK (operation<>'revise' OR definition_version>1),
    CHECK (operation<>'enable' OR enabled),
    CHECK (operation<>'disable' OR NOT enabled)
);
-- Stable command identity joins immutable receipt facts; no copied policy body.
CREATE TABLE platform_business_policy.audit (
    id uuid PRIMARY KEY REFERENCES platform_business_policy.command_receipts(command_id) ON DELETE RESTRICT,
    authority_version bigint NOT NULL CHECK (authority_version>=0),
    trace_id uuid NOT NULL
);
CREATE TABLE platform_business_policy.outbox (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY REFERENCES platform_business_policy.audit(id) ON DELETE RESTRICT
);
ALTER TABLE platform_business_policy.command_receipts ADD CONSTRAINT complete_command_evidence
    FOREIGN KEY(command_id) REFERENCES platform_business_policy.outbox(id)
    DEFERRABLE INITIALLY DEFERRED;

CREATE FUNCTION platform_business_policy.receipt_source() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM platform_business_policy.heads h
        WHERE (h.id,h.business_id,h.current_version,h.etag,h.enabled)=
        (NEW.policy_id,NEW.business_id,NEW.definition_version,NEW.head_etag,NEW.enabled)) THEN
        RAISE EXCEPTION 'policy receipt head mismatch' USING ERRCODE='23514';
    END IF;
    IF NEW.operation IN ('create','revise') AND NOT EXISTS (
        SELECT FROM platform_business_policy.versions v WHERE
        (v.policy_id,v.business_id,v.version,v.created_by)=
        (NEW.policy_id,NEW.business_id,NEW.definition_version,NEW.actor_id)) THEN
        RAISE EXCEPTION 'policy receipt author mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE FUNCTION platform_business_policy.mutation_evidence() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE operation_name text;
BEGIN
    operation_name:=CASE WHEN TG_OP='INSERT' THEN 'create'
        WHEN NEW.current_version<>OLD.current_version THEN 'revise'
        WHEN NEW.enabled THEN 'enable' ELSE 'disable' END;
    IF NOT EXISTS (SELECT FROM platform_business_policy.command_receipts r WHERE
        (r.policy_id,r.business_id,r.definition_version,r.head_etag,r.enabled,r.operation)=
        (NEW.id,NEW.business_id,NEW.current_version,NEW.etag,NEW.enabled,operation_name)) THEN
        RAISE EXCEPTION 'policy mutation requires command evidence' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER receipt_source BEFORE INSERT ON platform_business_policy.command_receipts
    FOR EACH ROW EXECUTE FUNCTION platform_business_policy.receipt_source();
CREATE CONSTRAINT TRIGGER mutation_evidence AFTER INSERT OR UPDATE ON platform_business_policy.heads
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION platform_business_policy.mutation_evidence();
DO $$ DECLARE relation_name text; BEGIN
    FOREACH relation_name IN ARRAY ARRAY['command_receipts','audit','outbox'] LOOP
        EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON platform_business_policy.%I
            FOR EACH ROW EXECUTE FUNCTION platform_business_policy.reject_history_change()',relation_name);
        EXECUTE format('CREATE TRIGGER no_truncate BEFORE TRUNCATE ON platform_business_policy.%I
            FOR EACH STATEMENT EXECUTE FUNCTION platform_business_policy.reject_history_change()',relation_name);
    END LOOP;
END; $$;
