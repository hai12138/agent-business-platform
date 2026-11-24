DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_identity.platform_users WHERE status = 'deleted') THEN
        RAISE EXCEPTION 'retain deleted platform users' USING ERRCODE = 'P1004';
    END IF;
END; $$;
ALTER TABLE platform_identity.platform_users DROP CONSTRAINT platform_users_status_check;
ALTER TABLE platform_identity.platform_users ADD CONSTRAINT platform_users_status_check
    CHECK (status IN ('enabled', 'disabled'));
