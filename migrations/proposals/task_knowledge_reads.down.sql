DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM platform_runtime.knowledge_reads) THEN
    RAISE EXCEPTION 'retained knowledge read evidence prevents removal';
  END IF;
END $$;
DROP TABLE platform_runtime.knowledge_reads;
DROP FUNCTION platform_runtime.knowledge_read_source_guard();
