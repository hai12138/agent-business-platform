-- Operational rollback retains cancelled/failed requests and immutable revisions/events.
-- With no terminal-attempt history, restore precisely the 0035 accepted-generation lifecycle.
-- No CASCADE: unknown downstream references must still refuse rollback atomically.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_business.analyst_turns WHERE status='cancelled')
        OR EXISTS (SELECT 1 FROM platform_business.analyst_turn_revisions
            WHERE payload->>'status'='cancelled')
        OR EXISTS (SELECT 1 FROM platform_business.analyst_outbox WHERE operation='analyst.cancelled') THEN
        RAISE EXCEPTION 'retain Analyst cancellation history; disable admission instead';
    END IF;
    IF EXISTS (SELECT 1 FROM platform_business.analyst_turns WHERE status='failed')
        OR EXISTS (SELECT 1 FROM platform_business.analyst_turn_revisions
            WHERE payload->>'status'='failed')
        OR EXISTS (SELECT 1 FROM platform_business.analyst_outbox WHERE operation='analyst.failed') THEN
        RAISE EXCEPTION 'retain Analyst failure history; disable admission instead';
    END IF;
    IF EXISTS (SELECT 1 FROM platform_business.analyst_archives)
        OR EXISTS (SELECT 1 FROM platform_business.analyst_outbox WHERE operation='analyst.archived') THEN
        RAISE EXCEPTION 'retain Analyst archive history; disable admission instead';
    END IF;
END; $$;
DROP TRIGGER IF EXISTS analyst_archive_complete ON platform_business.analyst_conversations;
DROP TRIGGER IF EXISTS analyst_archive_outbox_source ON platform_business.analyst_outbox;
DROP INDEX IF EXISTS platform_business.analyst_archived_event;
DROP TABLE IF EXISTS platform_business.analyst_archives;
DROP FUNCTION IF EXISTS platform_business.analyst_archive_completion_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_archive_outbox_guard();
DROP FUNCTION IF EXISTS platform_business.analyst_archive_guard();
CREATE OR REPLACE TRIGGER analyst_outbox_source BEFORE INSERT ON platform_business.analyst_outbox
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_outbox_guard();
DROP TRIGGER IF EXISTS analyst_cancel_source ON platform_business.analyst_turns;
DROP FUNCTION IF EXISTS platform_business.analyst_cancel_guard();
DROP TRIGGER IF EXISTS analyst_failure_source ON platform_business.analyst_turns;
DROP FUNCTION IF EXISTS platform_business.analyst_failure_guard();
CREATE OR REPLACE TRIGGER analyst_turn_source BEFORE INSERT OR UPDATE ON platform_business.analyst_turns
FOR EACH ROW EXECUTE FUNCTION platform_business.analyst_turn_guard();
ALTER TABLE platform_business.analyst_turns DROP CONSTRAINT analyst_turns_status_check;
ALTER TABLE platform_business.analyst_turns ADD CONSTRAINT analyst_turns_status_check
    CHECK (status IN ('accepted','generating','questions','proposal'));
ALTER TABLE platform_business.analyst_outbox DROP CONSTRAINT analyst_outbox_operation_check;
ALTER TABLE platform_business.analyst_outbox ADD CONSTRAINT analyst_outbox_operation_check
    CHECK (operation IN ('analyst.created','analyst.accepted','analyst.generating',
        'analyst.questions','analyst.proposal','analyst.confirmed'));
ALTER TABLE platform_business.analyst_outbox DROP CONSTRAINT analyst_outbox_check;
ALTER TABLE platform_business.analyst_outbox ADD CONSTRAINT analyst_outbox_check
    CHECK ((turn_id IS NULL AND revision IS NULL AND confirmation_id IS NULL AND operation='analyst.created')
        OR (turn_id IS NOT NULL AND revision IS NOT NULL AND confirmation_id IS NULL
            AND operation IN ('analyst.accepted','analyst.generating','analyst.questions','analyst.proposal'))
        OR (turn_id IS NULL AND revision IS NULL AND confirmation_id IS NOT NULL AND operation='analyst.confirmed'));
