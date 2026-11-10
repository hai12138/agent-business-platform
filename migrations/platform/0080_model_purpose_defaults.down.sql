-- CR-PLATFORM-SIMPLIFY-001 3b-1 rollback: drop only the additive defaults objects.
-- The widened outbox CHECK constraints stay: outbox rows are immutable, so once a
-- purpose_default event exists the narrow 0048/0069 boundary cannot be restored;
-- the superset is removed with the schema by the owning migrations' down files.
DROP TRIGGER IF EXISTS purpose_default_guard ON platform_model_governance.purpose_default;
DROP TRIGGER IF EXISTS purpose_default_revision_immutable
    ON platform_model_governance.purpose_default_revision;
DROP FUNCTION IF EXISTS platform_model_governance.purpose_default_guard();
DROP TABLE IF EXISTS platform_model_governance.purpose_default_revision;
DROP TABLE IF EXISTS platform_model_governance.purpose_default;
