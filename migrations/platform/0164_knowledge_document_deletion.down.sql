DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_content.document_deletion) THEN
        RAISE EXCEPTION 'retained document deletions' USING ERRCODE = '23514';
    END IF;
END; $$;
DROP TABLE platform_content.document_deletion;
DROP FUNCTION platform_content.document_deletion_guard();
