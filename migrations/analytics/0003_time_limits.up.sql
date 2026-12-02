-- CR-TIME-LIMIT-001: handling time limits (seconds) from the frozen Business version, projected per
-- instance and per node handling. Overdue is computed at query time in the generated views; the
-- existing node_fact.overdue column stays unused (NULL).
ALTER TABLE analytics.node_fact ADD COLUMN time_limit_seconds bigint NULL
    CHECK (time_limit_seconds IS NULL OR time_limit_seconds > 0);
ALTER TABLE analytics.process_instance ADD COLUMN time_limit_seconds bigint NULL
    CHECK (time_limit_seconds IS NULL OR time_limit_seconds > 0);
