-- Only reversible while no enterprise Action execution or test evidence exists.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM platform_agent.enterprise_action_executions)
        OR EXISTS (SELECT 1 FROM platform_publication.enterprise_action_executions) THEN
        RAISE EXCEPTION 'retain enterprise Action evidence; pause admission and dispatch for rollback';
    END IF;
END; $$;
DROP TRIGGER IF EXISTS enterprise_action_execution_registry
    ON platform_publication.enterprise_action_executions;
ALTER TABLE platform_publication.execution_evidence DROP CONSTRAINT IF EXISTS execution_evidence_check;
ALTER TABLE platform_publication.execution_evidence ADD CONSTRAINT execution_evidence_check
    CHECK (((kind = 'query'::text) AND (query_id = id) AND (action_id IS NULL)
        OR ((kind = 'action'::text) AND (action_id = id) AND (query_id IS NULL))) IS TRUE);
ALTER TABLE platform_publication.execution_evidence
    DROP CONSTRAINT IF EXISTS execution_evidence_enterprise_action_fkey;
ALTER TABLE platform_publication.execution_evidence DROP COLUMN IF EXISTS enterprise_action_id;
CREATE OR REPLACE FUNCTION platform_publication.execution_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_publication.candidates
        WHERE id=NEW.candidate_id AND lower(payload->'declaration'->>'kind')=NEW.kind)
        OR NOT (EXISTS (SELECT 1 FROM platform_publication.query_executions
            WHERE id=NEW.query_id AND actor_id=NEW.actor_id)
        OR EXISTS (SELECT 1 FROM platform_publication.action_executions
            WHERE id=NEW.action_id AND actor_id=NEW.actor_id)) THEN
        RAISE EXCEPTION 'execution evidence source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
DROP TABLE platform_publication.enterprise_action_executions;
DROP FUNCTION platform_publication.register_enterprise_action_execution();
DROP FUNCTION platform_publication.enterprise_action_execution_source_guard();
DROP TABLE platform_agent.enterprise_action_executions;
DROP FUNCTION platform_agent.enterprise_action_execution_source_guard();
