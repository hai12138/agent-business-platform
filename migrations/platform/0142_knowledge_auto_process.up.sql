-- CR-KNOWLEDGE-SIMPLIFY-20261207: automatic knowledge processing per source revision (one row
-- per asset and source revision; identifiers and a stable failure code only).
CREATE TABLE platform_content.auto_process (
    asset_id uuid NOT NULL,
    source_revision integer NOT NULL CHECK (source_revision >= 1),
    actor_id uuid NOT NULL,
    generation_id uuid NULL,
    command_id uuid NULL,
    publication_id uuid NULL,
    state text NOT NULL CHECK (state IN ('processing', 'published', 'failed')),
    error_code text NULL CHECK (error_code IS NULL OR length(error_code) <= 120),
    attempts integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (asset_id, source_revision)
);
CREATE INDEX auto_process_open ON platform_content.auto_process (updated_at) WHERE state = 'processing';
