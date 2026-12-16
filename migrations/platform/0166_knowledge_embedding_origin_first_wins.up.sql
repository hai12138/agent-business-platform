-- The first dispatch of an exact embedding input used to become its permanent "origin", even when its
-- outcome was unknown or failed. A later command asking for the same text then found an origin that
-- could never be reused and was refused for ever (the document could not be processed again). The
-- origin row stays what it was; a later, explicit command may now dispatch the same input again (its
-- own dispatch, claim and charge) and the repository reuses only a SUCCEEDED dispatch.
CREATE OR REPLACE FUNCTION platform_knowledge_execution.retain_embedding_origin() RETURNS trigger
LANGUAGE plpgsql AS $$ BEGIN
  INSERT INTO platform_knowledge_execution.embedding_origin(engine_id,model,request_digest,dispatch_id)
  SELECT c.engine_id,b.payload->'model',NEW.request_digest,NEW.id
  FROM platform_knowledge_execution.command c
  JOIN platform_knowledge_execution.budget b ON b.id=c.budget_id WHERE c.id=NEW.command_id
  ON CONFLICT DO NOTHING;
  RETURN NEW;
END $$;
