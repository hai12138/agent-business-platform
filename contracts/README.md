# Platform contracts

Contracts in this directory are versioned interfaces shared across process or runtime seams. They contain platform vocabulary and opaque references, never secrets, provider-private DTOs, permission policy, Business Rules, or prompt instructions.

The S1-01 identity HTTP contract is emitted from the FastAPI application as OpenAPI 3.1. Its versioned /v1 routes and Pydantic request/response models are verified in apps/api/tests/test_identity_api.py; OIDC resolution accepts only the minimal iss and sub claims.

The S1-02 organization HTTP contract is emitted from the same application. Its /v1 routes cover Organizations, Organization Units, paths, ancestors, descendants, memberships, lifecycle changes, controlled deletion, and external organization bindings without exposing roles or permissions.

The S1-03 [Role Catalog v1 contract](role-catalog.v1.md) adds separate Platform Role and enterprise-global
Business Role catalogs, user assignments and retained lifecycle/history. OpenAPI remains generated
from typed FastAPI models. Role facts are not permission decisions; the approved role-owned
Transactional Outbox records pending events without introducing dispatch or authorization enforcement.
