# Accepted ADR Index

The ADRs below are accepted P0 decisions. Baseline documents explain the complete current rules;
ADRs preserve the hard-to-reverse decision and rationale already recorded.

| ADR | Decision |
| --- | --- |
| [0001](0001-workflow-engine-and-designer.md) | Flowable 8.0.0 and bpmn-js 18.28.0 behind the platform workflow adapter |
| [0002](0002-dsh-runtime-adapter.md) | DSH behind a separately versioned platform gateway |
| [0003](0003-identity.md) | Keycloak authenticates; platform owns durable identity |
| [0004](0004-authorization.md) | PyCasbin behind platform-owned authorization |
| [0005](0005-postgresql-ownership.md) | PostgreSQL with isolated platform/Keycloak/Flowable ownership |
| [0006](0006-versioning-and-dependency-snapshot.md) | Promote exact immutable dependency snapshots |
| [0007](0007-business-capability-contract.md) | Business Capability is the runtime seam |

No new ADR was created during P0 consolidation. Existing ADRs cover the frozen high-impact
technology/boundary decisions, while product/UI/DoD rules belong in the canonical baseline. Creating
a new ADR without recorded alternatives and rationale would invent a decision history.
