-- CR-KNOWLEDGE-DOCUMENT-DELETE-20261216: deleting a document from a knowledge base.
-- One row per (asset, file): the deletion fact is immutable from the moment it is recorded (retrieval,
-- original-text reads and citations exclude the document at once); only the engine-side outcome columns
-- change, and only forward (pending -> deleted | failed, failed -> deleted | failed).
CREATE TABLE platform_content.document_deletion (
    asset_id uuid NOT NULL,
    file_id uuid NOT NULL,
    label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 500),
    requested_by uuid NOT NULL REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT,
    trace_id uuid NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    engine_state text NOT NULL DEFAULT 'pending' CHECK (engine_state IN ('pending', 'deleted', 'failed')),
    engine_code text NULL CHECK (engine_code IS NULL OR engine_code ~ '^[a-z][a-z0-9_]{0,99}$'),
    engine_at timestamptz NULL,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    PRIMARY KEY (asset_id, file_id)
);
CREATE FUNCTION platform_content.document_deletion_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'document deletion facts are retained' USING ERRCODE = '23514';
    END IF;
    IF NEW.asset_id <> OLD.asset_id OR NEW.file_id <> OLD.file_id OR NEW.label <> OLD.label
        OR NEW.requested_by <> OLD.requested_by OR NEW.trace_id <> OLD.trace_id
        OR NEW.requested_at <> OLD.requested_at OR NEW.attempts < OLD.attempts
        OR OLD.engine_state = 'deleted' AND NEW.engine_state <> 'deleted' THEN
        RAISE EXCEPTION 'invalid document deletion transition' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER document_deletion_guard BEFORE UPDATE OR DELETE ON platform_content.document_deletion
    FOR EACH ROW EXECUTE FUNCTION platform_content.document_deletion_guard();
