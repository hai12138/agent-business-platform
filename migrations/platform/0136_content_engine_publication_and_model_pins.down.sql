-- Disposable fixture only. Operational rollback retains content facts.
ALTER TABLE platform_content.asset_revision DROP CONSTRAINT asset_revision_knowledge_models_check,
    DROP COLUMN embedding_registry_id, DROP COLUMN embedding_revision,
    DROP COLUMN reranker_registry_id, DROP COLUMN reranker_revision;
DROP TABLE platform_content.publication, platform_content.engine_binding;
