-- Disposable fixture only: commands that only the administrator rule allowed block this down.
DO $downgrade$
BEGIN
    IF EXISTS (
        SELECT 1 FROM platform_knowledge_execution.command c
        JOIN platform_knowledge_execution.budget b ON b.id=c.budget_id
        WHERE b.owner_id<>c.actor_id AND b.payload->>'audience'<>'authorized_knowledge_readers'
    ) THEN
        RAISE EXCEPTION 'administrator-started commands retained';
    END IF;
END $downgrade$;
CREATE OR REPLACE FUNCTION platform_knowledge_execution.command_guard()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
DECLARE b jsonb; g platform_content.configured_generation;
BEGIN
  IF TG_OP='DELETE' THEN RAISE EXCEPTION 'knowledge_command_immutable'; END IF;
  IF TG_OP='UPDATE' THEN
    IF (to_jsonb(NEW)-'status'-'revision') IS DISTINCT FROM (to_jsonb(OLD)-'status'-'revision')
      OR NEW.revision<>OLD.revision+1 OR NOT (
        (OLD.status='queued' AND NEW.status IN ('running','failed')) OR
        (OLD.status='running' AND NEW.status IN ('waiting_engine','unknown','completed','failed')) OR
        (OLD.status='waiting_engine' AND NEW.status IN ('running','unknown','completed','failed')) OR
        (OLD.status='unknown' AND NEW.status IN ('waiting_engine','completed','failed'))
      ) THEN RAISE EXCEPTION 'knowledge_state_conflict'; END IF;
    IF (NEW.status IN ('completed','failed') OR OLD.status='unknown') AND EXISTS (
      SELECT 1 FROM platform_knowledge_execution.dispatch d
      JOIN platform_knowledge_execution.claim cl ON cl.dispatch_id=d.id
      LEFT JOIN platform_knowledge_execution.result r ON r.dispatch_id=d.id
      WHERE d.command_id=NEW.id AND (r.dispatch_id IS NULL OR r.payload->>'disposition'='unknown')
        AND NOT EXISTS (SELECT 1 FROM platform_knowledge_execution.engine_recovery er
          WHERE er.dispatch_id=d.id)
    ) THEN RAISE EXCEPTION 'knowledge_unresolved_dispatch'; END IF;
    RETURN NEW;
  END IF;
  IF NEW.status<>'queued' OR NEW.revision<>1 THEN RAISE EXCEPTION 'knowledge_initial_state'; END IF;
  SELECT payload INTO STRICT b FROM platform_knowledge_execution.budget WHERE id=NEW.budget_id;
  SELECT * INTO STRICT g FROM platform_content.configured_generation WHERE id=NEW.generation_id;
  IF (b->>'generation_id')::uuid<>NEW.generation_id
    OR b->>'configuration_digest'<>g.configuration_digest
    OR NEW.asset_id<>g.asset_id OR (NEW.payload->>'source_revision')::integer<>g.source_revision
    OR NEW.payload->>'source_digest'<>g.source_digest
    OR NEW.payload->>'configuration_digest'<>g.configuration_digest
    OR NEW.payload->>'kind'<>b->>'kind'
    OR ((b->>'owner_id')::uuid<>NEW.actor_id AND b->>'audience'<>'authorized_knowledge_readers')
    OR clock_timestamp()>=(b->>'expires_at')::timestamptz
  THEN RAISE EXCEPTION 'knowledge_budget_context'; END IF;
  RETURN NEW;
END $function$;
