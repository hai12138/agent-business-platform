-- Owned disposable fixture only. Never erase configured history to restore the old FK.
DO $$ BEGIN
    IF to_regclass('platform_content.processing_journal') IS NOT NULL THEN
        IF EXISTS (SELECT 1 FROM platform_content.processing_journal j
                   JOIN platform_content.processing_target t ON t.id=j.intent_id
                   WHERE t.configured_generation_id IS NOT NULL) THEN
            RAISE EXCEPTION 'configured processing history prevents downgrade';
        END IF;
        DROP TRIGGER guard_processing_target ON platform_content.processing_journal;
        ALTER TABLE platform_content.processing_journal
          DROP CONSTRAINT processing_journal_intent_id_fkey;
        ALTER TABLE platform_content.processing_journal ADD CONSTRAINT processing_journal_intent_id_fkey
          FOREIGN KEY(intent_id) REFERENCES platform_content.intent(id) ON DELETE RESTRICT;
    END IF;
END; $$;
DROP TABLE IF EXISTS platform_content.processing_admission;
DROP FUNCTION platform_content.guard_processing_target();
DROP TRIGGER capture_processing_target ON platform_content.intent;
DROP FUNCTION platform_content.capture_processing_target();
DROP TABLE platform_content.processing_target;
