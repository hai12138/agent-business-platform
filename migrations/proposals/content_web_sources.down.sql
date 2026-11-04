DO $$ BEGIN
  IF EXISTS(SELECT 1 FROM platform_content.web_origin)
    OR EXISTS(SELECT 1 FROM platform_content.file WHERE media_type='text/html')
  THEN RAISE EXCEPTION 'web_sources_retained'; END IF;
END $$;
DROP TABLE platform_content.web_origin;
ALTER TABLE platform_content.file ADD CONSTRAINT file_media_type_document_formats_check
  CHECK (media_type IN ('text/plain','text/markdown','application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document')) NOT VALID;
ALTER TABLE platform_content.file VALIDATE CONSTRAINT file_media_type_document_formats_check;
ALTER TABLE platform_content.file DROP CONSTRAINT file_media_type_web_check;
