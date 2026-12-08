-- Refuses while any enrollment link exists (they are audit evidence of who opened what).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_channel_wechat.enrollment_links) THEN
        RAISE EXCEPTION 'wechat enrollment links exist';
    END IF;
END $$;
ALTER TABLE platform_channel_wechat.login_attempts DROP COLUMN enrollment_link_id;
DROP TABLE platform_channel_wechat.enrollment_links;
