-- MySQL joins PostgreSQL and REST as a data source kind and a dataset kind.
DO $widen$
DECLARE name text;
BEGIN
    FOR name IN SELECT conname FROM pg_constraint
        WHERE conrelid = 'platform_integration.sources'::regclass AND contype = 'c'
          AND pg_get_constraintdef(oid) LIKE '%postgresql%' LOOP
        EXECUTE format('ALTER TABLE platform_integration.sources DROP CONSTRAINT %I', name);
    END LOOP;
    FOR name IN SELECT conname FROM pg_constraint
        WHERE conrelid = 'platform_dataset.datasets'::regclass AND contype = 'c'
          AND pg_get_constraintdef(oid) LIKE '%postgresql_relation%' LOOP
        EXECUTE format('ALTER TABLE platform_dataset.datasets DROP CONSTRAINT %I', name);
    END LOOP;
END $widen$;
ALTER TABLE platform_integration.sources ADD CONSTRAINT sources_kind_check
    CHECK (payload->>'kind' IN ('rest', 'postgresql', 'mysql', 'event'));
ALTER TABLE platform_dataset.datasets ADD CONSTRAINT datasets_kind_check
    CHECK (kind IN ('postgresql_relation', 'mysql_relation', 'rest_endpoint'));
