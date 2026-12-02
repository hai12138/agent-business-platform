-- Disposable fixture only: refuses once any migration other than this one was recorded by a deploy.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_deploy.applied_migration
               WHERE source = 'deploy' AND path NOT LIKE 'migrations/platform/0122\_%') THEN
        RAISE EXCEPTION 'deploy migration ledger retained';
    END IF;
END $downgrade$;
DROP TABLE platform_deploy.applied_migration;
DROP SCHEMA platform_deploy;
