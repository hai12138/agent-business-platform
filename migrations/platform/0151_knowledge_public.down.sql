DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_content.asset_public WHERE public) THEN
        RAISE EXCEPTION 'public knowledge bases exist';
    END IF;
END $$;
DROP TABLE platform_content.asset_public;
ALTER TABLE platform_content.asset ADD COLUMN IF NOT EXISTS public boolean NOT NULL DEFAULT false;
