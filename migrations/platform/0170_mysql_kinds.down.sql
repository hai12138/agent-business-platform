-- Disposable fixture only: a retained MySQL source or dataset blocks this down.
DO $downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM platform_integration.sources WHERE payload->>'kind' = 'mysql')
       OR EXISTS (SELECT 1 FROM platform_dataset.datasets WHERE kind = 'mysql_relation') THEN
        RAISE EXCEPTION 'mysql sources or datasets retained';
    END IF;
END $downgrade$;
ALTER TABLE platform_integration.sources DROP CONSTRAINT sources_kind_check;
ALTER TABLE platform_dataset.datasets DROP CONSTRAINT datasets_kind_check;
ALTER TABLE platform_integration.sources ADD CONSTRAINT sources_kind_check
    CHECK (payload->>'kind' IN ('rest', 'postgresql', 'event'));
ALTER TABLE platform_dataset.datasets ADD CONSTRAINT datasets_kind_check
    CHECK (kind IN ('postgresql_relation', 'rest_endpoint'));
