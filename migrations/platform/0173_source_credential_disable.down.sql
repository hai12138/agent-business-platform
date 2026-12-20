-- Disposable fixture only: a disabled credential or its event blocks this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_integration.credentials WHERE disabled_at IS NOT NULL)
       OR EXISTS (SELECT 1 FROM platform_integration.credential_events WHERE action = 'disabled') THEN
        RAISE EXCEPTION 'disabled credentials retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_integration.credential_events DROP CONSTRAINT credential_events_action_check;
ALTER TABLE platform_integration.credential_events ADD CONSTRAINT credential_events_action_check
    CHECK (action IN ('created', 'replaced', 'revealed'));
ALTER TABLE platform_integration.credentials DROP COLUMN disabled_at;
