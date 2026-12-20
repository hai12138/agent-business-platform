-- CR-LIVE-TEST-FIXES-20261221: a page-entered source credential can be disabled; it then resolves
-- for nothing, is no longer listed or revealed, and the disable is an append-only event.
ALTER TABLE platform_integration.credentials ADD COLUMN disabled_at timestamptz NULL;
DO $up$
DECLARE c record;
BEGIN
    FOR c IN SELECT conname FROM pg_constraint
             WHERE conrelid = 'platform_integration.credential_events'::regclass AND contype = 'c'
               AND pg_get_constraintdef(oid) LIKE '%revealed%'
    LOOP
        EXECUTE format('ALTER TABLE platform_integration.credential_events DROP CONSTRAINT %I', c.conname);
    END LOOP;
END $up$;
ALTER TABLE platform_integration.credential_events ADD CONSTRAINT credential_events_action_check
    CHECK (action IN ('created', 'replaced', 'revealed', 'disabled'));
