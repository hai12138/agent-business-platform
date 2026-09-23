# Platform contracts

Contracts in this directory are versioned interfaces shared across process or runtime seams.
They contain platform vocabulary, typed policy schemas and opaque references, never secrets,
provider-private DTOs, deployed grants, executable user policy expressions, Business Rules or prompts.

The S1-01 identity HTTP contract is emitted from the FastAPI application as OpenAPI 3.1. Its versioned /v1 routes and Pydantic request/response models are verified in apps/api/tests/test_identity_api.py; OIDC resolution accepts only the minimal iss and sub claims.

The S1-02 organization HTTP contract is emitted from the same application. Its /v1 routes cover Organizations, Organization Units, paths, ancestors, descendants, memberships, lifecycle changes, controlled deletion, and external organization bindings without exposing roles or permissions.

The S1-03 [Role Catalog v1 contract](role-catalog.v1.md) adds separate Platform Role and enterprise-global
Business Role catalogs, user assignments and retained lifecycle/history. OpenAPI remains generated
from typed FastAPI models. Role facts are not permission decisions; the approved role-owned
Transactional Outbox records pending events without introducing dispatch or authorization enforcement.

The S1-04/05 [Access Control v1 contract](access-control.v1.md) adds verified typed subjects,
policy/version management, minimal Human User reads and separate machine binding/assignment
administration. The production `agent_platform_api.main:app` protects every `/v1` operation;
OpenAPI documents bearer security. Existing catalog DTOs are preserved, but they are no longer
publicly callable without current authorization. The unchanged S1 service-contract factory tests
remain isolated from production composition. A raw `iss/sub` resolution request is a protected
administrative lookup, never authentication or proof that the caller owns that identity.

The additive S2 [Business Modeling v1 contract](business-modeling.v1.md) introduces typed Business
Draft/Revision, proposals, resource binding, readiness and immutable Frozen candidates. Frozen is
not Published; no Runtime endpoint or implicit administrator grant is added.

Approved CR-S3-001 adds the opt-in [Business Modeling v2 contract foundation](business-modeling.v2.md)
and independently granted Human Task action catalog entries. This checkpoint preserves v1 and
introduced no runtime endpoint in CP1. Approved CR-S3-002 A fixes lifecycle semantics. The
[Workflow Runtime v1 contract](workflow-runtime.v1.md) tracks the subsequent TEST command,
deployment, persistence and authorization boundary. The S3 task distinguishes each checkpoint
from full lifecycle, browser and real-runtime acceptance.

Approved CR-S4-001 adds the opt-in [Blueprint v3 capability node contract](business-modeling.v3.md)
and [Enterprise Capability contract](enterprise-capability.v1.md). Current S4 checkpoints distinguish
the service/registry/real-provider evidence from pending HTTP, worker and Figma UI composition.
