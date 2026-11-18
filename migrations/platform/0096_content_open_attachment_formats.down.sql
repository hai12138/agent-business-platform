-- Disposable fixture only: files outside the previous format list or size block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_content.file
               WHERE media_type NOT IN ('text/plain','text/markdown','application/pdf',
                   'application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/html')
                  OR byte_length > 2097152) THEN
        RAISE EXCEPTION 'open attachment formats or sizes retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_content.file DROP CONSTRAINT IF EXISTS file_media_type_pattern_check;
ALTER TABLE platform_content.file DROP CONSTRAINT IF EXISTS file_byte_length_check;
ALTER TABLE platform_content.file ADD CONSTRAINT file_media_type_web_check
    CHECK (media_type IN ('text/plain','text/markdown','application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/html'));
ALTER TABLE platform_content.file ADD CONSTRAINT file_byte_length_check
    CHECK (byte_length >= 1 AND byte_length <= 2097152);
