-- The deploy ledger also records the files of a fresh install (tools/local_runtime/install.py).
ALTER TABLE platform_deploy.applied_migration DROP CONSTRAINT applied_migration_source_check;
ALTER TABLE platform_deploy.applied_migration ADD CONSTRAINT applied_migration_source_check
    CHECK (source IN ('backfill', 'deploy', 'fresh_install'));
