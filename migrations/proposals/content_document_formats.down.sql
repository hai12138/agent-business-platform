-- Compatibility rollback refuses removal while any newly supported original is retained.
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM platform_content.file
             WHERE media_type NOT IN ('text/plain','text/markdown')) THEN
    RAISE EXCEPTION 'retained binary originals require document-format support';
  END IF;
END $$;
ALTER TABLE platform_content.file ADD CONSTRAINT file_media_type_check
  CHECK (media_type IN ('text/plain','text/markdown'));
ALTER TABLE platform_content.file DROP CONSTRAINT file_media_type_document_formats_check;
