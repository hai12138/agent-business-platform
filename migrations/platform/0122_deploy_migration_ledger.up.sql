-- CR-LOCAL-DEPLOY-001: which migration files have been applied to which database (platform or
-- analytics). Lets tools/local_deploy.py find pending migrations; rows only name the file and its checksum.
CREATE SCHEMA platform_deploy;
CREATE TABLE platform_deploy.applied_migration (
    database text NOT NULL CHECK (database IN ('platform', 'analytics')),
    path text NOT NULL CHECK (char_length(path) BETWEEN 1 AND 300),
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
    source text NOT NULL CHECK (source IN ('backfill', 'deploy')),
    applied_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (database, path)
);
