-- Approved current-local system completion L04. Preserve every existing file byte/row.
-- The replacement broadens only retained original media types, not processing/publication.
ALTER TABLE platform_content.file ADD CONSTRAINT file_media_type_document_formats_check
  CHECK (media_type IN ('text/plain','text/markdown','application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document')) NOT VALID;
ALTER TABLE platform_content.file VALIDATE CONSTRAINT file_media_type_document_formats_check;
ALTER TABLE platform_content.file DROP CONSTRAINT file_media_type_check;
