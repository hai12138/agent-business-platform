# Workflow Engine Adapter

This module will implement the platform-owned `WorkflowEngineAdapter` interface. Browser code and business modules call the platform interface; only this adapter may call Flowable public REST interfaces and map Flowable DTOs/errors into platform contracts.

Flowable alone owns its database, credentials, schema migrations, and `ACT_*` tables. Direct JDBC access, private-table reads/writes, and starting a release by an unqualified “latest” process key are forbidden.
