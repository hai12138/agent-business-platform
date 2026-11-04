-- Compatibility rollback refuses any retained normal execution fact.
DO $$ BEGIN
  IF EXISTS(SELECT 1 FROM platform_knowledge_execution.budget)
    OR EXISTS(SELECT 1 FROM platform_knowledge_execution.command)
  THEN RAISE EXCEPTION 'knowledge_execution_retained'; END IF;
END $$;
DROP TABLE platform_knowledge_execution.publication;
DROP TABLE platform_knowledge_execution.engine_recovery;
DROP TABLE platform_knowledge_execution.embedding_reuse;
DROP TABLE platform_knowledge_execution.embedding_origin;
DROP TABLE platform_knowledge_execution.result;
DROP TABLE platform_knowledge_execution.claim;
DROP TABLE platform_knowledge_execution.dispatch;
DROP TABLE platform_knowledge_execution.state;
DROP TABLE platform_knowledge_execution.command;
DROP TABLE platform_knowledge_execution.budget;
DROP FUNCTION platform_knowledge_execution.result_guard();
DROP FUNCTION platform_knowledge_execution.claim_guard();
DROP FUNCTION platform_knowledge_execution.dispatch_guard();
DROP FUNCTION platform_knowledge_execution.state_required();
DROP FUNCTION platform_knowledge_execution.state_guard();
DROP FUNCTION platform_knowledge_execution.command_guard();
DROP FUNCTION platform_knowledge_execution.engine_recovery_guard();
DROP FUNCTION platform_knowledge_execution.embedding_reuse_guard();
DROP FUNCTION platform_knowledge_execution.embedding_origin_guard();
DROP FUNCTION platform_knowledge_execution.retain_embedding_origin();
DROP FUNCTION platform_knowledge_execution.publication_guard();
DROP SCHEMA platform_knowledge_execution;
