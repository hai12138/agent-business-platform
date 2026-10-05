-- Bridge exact identities into the existing journal; no engine or startup activation.
CREATE TABLE platform_content.processing_target (
    id uuid PRIMARY KEY,
    legacy_intent_id uuid UNIQUE REFERENCES platform_content.intent(id) ON DELETE RESTRICT,
    configured_generation_id uuid UNIQUE
      REFERENCES platform_content.configured_generation(id) ON DELETE RESTRICT,
    CHECK (num_nonnulls(legacy_intent_id,configured_generation_id)=1),
    CHECK (legacy_intent_id IS NULL OR id=legacy_intent_id)
);
INSERT INTO platform_content.processing_target(id,legacy_intent_id)
SELECT id,id FROM platform_content.intent;
CREATE TRIGGER immutable_processing_target BEFORE UPDATE OR DELETE
ON platform_content.processing_target
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE FUNCTION platform_content.capture_processing_target() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO platform_content.processing_target(id,legacy_intent_id) VALUES (NEW.id,NEW.id);
    RETURN NEW;
END; $$;
CREATE TRIGGER capture_processing_target AFTER INSERT ON platform_content.intent
FOR EACH ROW EXECUTE FUNCTION platform_content.capture_processing_target();
ALTER TABLE platform_content.processing_journal DROP CONSTRAINT processing_journal_intent_id_fkey;
ALTER TABLE platform_content.processing_journal ADD CONSTRAINT processing_journal_intent_id_fkey
FOREIGN KEY(intent_id) REFERENCES platform_content.processing_target(id) ON DELETE RESTRICT;
CREATE FUNCTION platform_content.guard_processing_target() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE target_generation uuid; target_asset uuid; target_revision integer;
BEGIN
    SELECT COALESCE(i.generation_id,g.id), COALESCE(i.asset_id,g.asset_id),
           COALESCE(i.revision,g.source_revision)
    INTO target_generation,target_asset,target_revision
    FROM platform_content.processing_target t
    LEFT JOIN platform_content.intent i ON i.id=t.legacy_intent_id
    LEFT JOIN platform_content.configured_generation g ON g.id=t.configured_generation_id
    WHERE t.id=NEW.intent_id;
    IF NOT FOUND OR (NEW.state->>'generation_id')::uuid IS DISTINCT FROM target_generation
       OR (NEW.state->>'asset_id')::uuid IS DISTINCT FROM target_asset
       OR (NEW.state->>'source_revision')::integer IS DISTINCT FROM target_revision THEN
        RAISE EXCEPTION 'processing target identity mismatch';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER guard_processing_target BEFORE INSERT ON platform_content.processing_journal
FOR EACH ROW EXECUTE FUNCTION platform_content.guard_processing_target();
CREATE TABLE platform_content.processing_admission (
    intent_id uuid NOT NULL,
    state_revision integer NOT NULL,
    evidence_id uuid NOT NULL,
    evidence_digest text NOT NULL CHECK (evidence_digest ~ '^[0-9a-f]{64}$'),
    evidence jsonb NOT NULL,
    execution_allowed boolean NOT NULL DEFAULT false CHECK (NOT execution_allowed),
    PRIMARY KEY(intent_id,state_revision),
    FOREIGN KEY(intent_id,state_revision)
      REFERENCES platform_content.processing_journal(intent_id,state_revision) ON DELETE RESTRICT,
    CHECK (evidence->>'provenance' IS NOT NULL AND evidence->>'provenance'='contract_fixture'),
    CHECK (evidence->>'id' IS NOT NULL AND (evidence->>'id')::uuid=evidence_id)
);
CREATE TRIGGER immutable_processing_admission BEFORE UPDATE OR DELETE
ON platform_content.processing_admission
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
CREATE INDEX processing_admission_evidence ON platform_content.processing_admission(evidence_id);
