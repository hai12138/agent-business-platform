-- Refuses while any visitor record or visitor conversation exists (they are retained for 30 days).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_visitor.visitors)
       OR EXISTS (SELECT 1 FROM platform_visitor.conversations) THEN
        RAISE EXCEPTION 'visitor records exist';
    END IF;
END $$;
ALTER TABLE platform_content.asset DROP COLUMN IF EXISTS public;
CREATE TEMP TABLE visitor_system_users ON COMMIT DROP AS
    SELECT platform_user_id FROM platform_visitor.system_users;
DROP TABLE platform_visitor.conversations;
DROP TABLE platform_visitor.visitors;
DROP TABLE platform_visitor.system_users;
DELETE FROM platform_identity.platform_users WHERE id IN (SELECT platform_user_id FROM visitor_system_users);
DROP SCHEMA platform_visitor;
