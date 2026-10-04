-- Shared Outbox is retained here and remains owned by 0048.
ALTER TABLE IF EXISTS platform_model_governance.policy
    DROP CONSTRAINT IF EXISTS policy_current_revision;
DROP TABLE IF EXISTS platform_model_governance.policy_parent_reference;
DROP TABLE IF EXISTS platform_model_governance.policy_model_reference;
DROP TABLE IF EXISTS platform_model_governance.policy_revision;
DROP TABLE IF EXISTS platform_model_governance.policy;
DROP FUNCTION IF EXISTS platform_model_governance.policy_scope_guard();
DROP FUNCTION IF EXISTS platform_model_governance.policy_edges_complete();
DROP FUNCTION IF EXISTS platform_model_governance.policy_edges_guard();
DROP FUNCTION IF EXISTS platform_model_governance.policy_revision_guard();
