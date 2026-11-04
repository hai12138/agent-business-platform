-- Approved current-local L04. Retain original HTML with its capture provenance.
ALTER TABLE platform_content.file ADD CONSTRAINT file_media_type_web_check
  CHECK (media_type IN ('text/plain','text/markdown','application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/html')) NOT VALID;
ALTER TABLE platform_content.file VALIDATE CONSTRAINT file_media_type_web_check;
ALTER TABLE platform_content.file DROP CONSTRAINT file_media_type_document_formats_check;
CREATE TABLE platform_content.web_origin (
  file_id uuid PRIMARY KEY REFERENCES platform_content.file(id),
  url text NOT NULL CHECK (length(url) BETWEEN 1 AND 2000),
  captured_at timestamptz NOT NULL
);
CREATE TRIGGER immutable_web_origin BEFORE UPDATE OR DELETE ON platform_content.web_origin
FOR EACH ROW EXECUTE FUNCTION platform_content.immutable();
