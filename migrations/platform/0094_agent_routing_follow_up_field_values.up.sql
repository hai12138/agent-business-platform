-- D5: a follow-up round may carry only the test values of the fields the agent asked for.
ALTER TABLE platform_agent.routing_evaluation_follow_ups DROP CONSTRAINT IF EXISTS routing_evaluation_follow_ups_kind_check;
ALTER TABLE platform_agent.routing_evaluation_follow_ups ADD CONSTRAINT routing_evaluation_follow_ups_kind_check
    CHECK (kind IN ('candidate_choice','supplement','field_values'));
