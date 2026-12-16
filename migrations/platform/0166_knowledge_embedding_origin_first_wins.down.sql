CREATE OR REPLACE FUNCTION platform_knowledge_execution.retain_embedding_origin() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  INSERT INTO platform_knowledge_execution.embedding_origin(engine_id,model,request_digest,dispatch_id)
  SELECT c.engine_id,b.payload->'model',NEW.request_digest,NEW.id
  FROM platform_knowledge_execution.command c
  JOIN platform_knowledge_execution.budget b ON b.id=c.budget_id WHERE c.id=NEW.command_id;
  RETURN NEW;
END $$;
