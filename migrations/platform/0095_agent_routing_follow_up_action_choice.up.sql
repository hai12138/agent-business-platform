-- D5: a follow-up round may answer only an action question of the agent.
ALTER TABLE platform_agent.routing_evaluation_follow_ups DROP CONSTRAINT IF EXISTS routing_evaluation_follow_ups_kind_check;
ALTER TABLE platform_agent.routing_evaluation_follow_ups ADD CONSTRAINT routing_evaluation_follow_ups_kind_check
    CHECK (kind IN ('candidate_choice','supplement','field_values','action_choice'));
