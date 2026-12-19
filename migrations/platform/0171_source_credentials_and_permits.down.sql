-- Disposable fixture only: retained credentials, permits or their events block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_integration.credentials)
       OR EXISTS (SELECT 1 FROM platform_integration.credential_events)
       OR EXISTS (SELECT 1 FROM platform_integration.network_permits)
       OR EXISTS (SELECT 1 FROM platform_integration.network_permit_events) THEN
        RAISE EXCEPTION 'source credentials or permits retained';
    END IF;
END $downgrade$;
DROP TABLE platform_integration.network_permit_events;
DROP TABLE platform_integration.network_permits;
DROP TABLE platform_integration.credential_events;
DROP TABLE platform_integration.credentials;
DROP FUNCTION platform_integration.reject_event_change();
