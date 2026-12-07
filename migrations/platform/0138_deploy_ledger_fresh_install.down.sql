-- Disposable fixture only. Operational rollback retains ledger rows.
DELETE FROM platform_deploy.applied_migration WHERE source = 'fresh_install';
ALTER TABLE platform_deploy.applied_migration DROP CONSTRAINT applied_migration_source_check;
ALTER TABLE platform_deploy.applied_migration ADD CONSTRAINT applied_migration_source_check
    CHECK (source IN ('backfill', 'deploy'));
