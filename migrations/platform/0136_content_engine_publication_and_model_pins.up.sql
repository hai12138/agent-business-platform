-- Content storage that was created outside the ordered chain: the RAGFlow engine binding and
-- publication tables (also ensured idempotently by content/ragflow_index.py at startup) and the
-- embedding/reranker model pins of an asset revision read by content_repository.model_pins_available.
CREATE TABLE IF NOT EXISTS platform_content.engine_binding (
    asset_id uuid NOT NULL, revision integer NOT NULL, source_id uuid NOT NULL,
    file_id uuid NOT NULL, sha256 text NOT NULL, dataset_id text NOT NULL,
    document_id text NOT NULL, PRIMARY KEY (asset_id, revision, source_id));
CREATE TABLE IF NOT EXISTS platform_content.publication (
    asset_id uuid NOT NULL, revision integer NOT NULL, coverage jsonb NOT NULL,
    actor_id uuid NOT NULL, trace_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (asset_id, revision));
ALTER TABLE platform_content.asset_revision
    ADD COLUMN IF NOT EXISTS embedding_registry_id uuid,
    ADD COLUMN IF NOT EXISTS embedding_revision bigint,
    ADD COLUMN IF NOT EXISTS reranker_registry_id uuid,
    ADD COLUMN IF NOT EXISTS reranker_revision bigint;
DO $pins$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'asset_revision_knowledge_models_check'
                     AND conrelid = 'platform_content.asset_revision'::regclass) THEN
        ALTER TABLE platform_content.asset_revision ADD CONSTRAINT asset_revision_knowledge_models_check CHECK (
            ((embedding_registry_id IS NULL) = (embedding_revision IS NULL))
            AND ((reranker_registry_id IS NULL) = (reranker_revision IS NULL))
            AND (reranker_registry_id IS NULL OR embedding_registry_id IS NOT NULL)
            AND (embedding_revision IS NULL OR embedding_revision > 0)
            AND (reranker_revision IS NULL OR reranker_revision > 0));
    END IF;
END $pins$;
