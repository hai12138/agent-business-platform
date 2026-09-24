-- Guarded disposable fixtures only. Operational rollback pauses workers and retains all intents.
DROP TABLE IF EXISTS platform_publication.action_intents;
DROP FUNCTION IF EXISTS platform_publication.action_intent_source_guard();
