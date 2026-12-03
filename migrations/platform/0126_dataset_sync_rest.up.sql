-- Stage E2b: REST sync settings (nullable for PostgreSQL datasets).
ALTER TABLE platform_dataset.sync_config
    ADD COLUMN page_size integer NULL CHECK (page_size IS NULL OR page_size BETWEEN 1 AND 1000),
    ADD COLUMN requests_per_second numeric(4,1) NULL
        CHECK (requests_per_second IS NULL OR requests_per_second BETWEEN 0.1 AND 10);
