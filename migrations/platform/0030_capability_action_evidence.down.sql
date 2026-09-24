-- Only reversible before any Action evidence exists. Never orphan or downgrade publication proof.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_publication.action_executions) THEN
        RAISE EXCEPTION 'retain action evidence; pause admission and dispatch for rollback';
    END IF;
END; $$;
DROP TRIGGER IF EXISTS query_execution_registry ON platform_publication.query_executions;
DROP TRIGGER IF EXISTS test_execution_source ON platform_publication.tests;
ALTER TABLE platform_publication.tests DROP CONSTRAINT IF EXISTS test_execution_evidence_fk;
ALTER TABLE platform_publication.tests ADD CONSTRAINT tests_execution_ref_candidate_id_digest_fkey
FOREIGN KEY (execution_ref,candidate_id,digest) REFERENCES platform_publication.query_executions(id,candidate_id,digest);
DROP TABLE platform_publication.execution_evidence;
DROP TABLE platform_publication.action_executions;
DROP FUNCTION platform_publication.register_query_execution();
DROP FUNCTION platform_publication.register_action_execution();
DROP FUNCTION platform_publication.execution_source_guard();
DROP FUNCTION platform_publication.action_execution_source_guard();
DROP FUNCTION platform_publication.test_execution_source_guard();
