-- Disposable fixture only: retained site accounts and pending actions block this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_browser.site_credential)
       OR EXISTS (SELECT 1 FROM platform_browser.pending_action) THEN
        RAISE EXCEPTION 'browser site accounts or pending actions retained';
    END IF;
END $downgrade$;
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_browser.step WHERE tool_name IN
        ('browser_accounts', 'browser_login', 'browser_act', 'browser_ask_user')) THEN
        RAISE EXCEPTION 'browser steps of the D2 tools retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_browser.step DROP CONSTRAINT step_tool_name_check;
ALTER TABLE platform_browser.step ADD CONSTRAINT step_tool_name_check CHECK (tool_name IN
    ('browser_open', 'browser_read', 'browser_follow_link', 'browser_scroll', 'browser_type'));
DROP TABLE platform_browser.pending_action;
DROP TABLE platform_browser.site_credential;
