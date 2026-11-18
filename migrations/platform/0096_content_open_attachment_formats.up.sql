-- 6A-5 phase A: attachments accept any well-formed media type and up to 50 MB per file.
DO $up$
DECLARE c record;
BEGIN
    FOR c IN SELECT conname FROM pg_constraint
             WHERE conrelid = 'platform_content.file'::regclass AND contype = 'c'
               AND (pg_get_constraintdef(oid) LIKE '%media_type%'
                    OR pg_get_constraintdef(oid) LIKE '%byte_length >=%')
    LOOP
        EXECUTE format('ALTER TABLE platform_content.file DROP CONSTRAINT %I', c.conname);
    END LOOP;
END $up$;
ALTER TABLE platform_content.file ADD CONSTRAINT file_media_type_pattern_check
    CHECK (length(media_type) <= 127
           AND media_type ~ '^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$');
ALTER TABLE platform_content.file ADD CONSTRAINT file_byte_length_check
    CHECK (byte_length >= 1 AND byte_length <= 52428800);
