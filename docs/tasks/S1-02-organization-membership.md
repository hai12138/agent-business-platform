# Phase 4 / S1-02 — Organization + Membership

## Goal

Establish platform-owned Organizations, hierarchical Organization Units, Platform User memberships, and source-qualified external bindings without implementing roles, permissions, or business semantics.

## Authorized scope

- Stable platform-generated IDs for Organizations and Organization Units.
- Multi-level Organization Unit trees with path, ancestor, and descendant queries.
- Platform User membership in multiple units with at most one active primary membership.
- Enabled, disabled, and archived organization lifecycle states.
- Source-qualified external bindings whose external IDs are never platform primary keys.
- Controlled physical deletion that fails closed for children, memberships, or external bindings; lifecycle changes are the preferred V1 removal strategy.
- Domain/application interface, FastAPI contract, in-memory adapter, Psycopg adapter, platform-owned migration, and tests.
- Parameterized SQL restricted to platform-owned PostgreSQL schemas.

## Confirmed test seams

1. OrganizationService is the application interface for organization creation, hierarchy mutation/query, membership, lifecycle, external bindings, and controlled deletion.
2. FastAPI /v1 organization routes are the HTTP contract interface.
3. PostgresOrganizationRepository plus OrganizationMigrationRunner is the PostgreSQL adapter seam.

Tests assert observable behavior through these interfaces. PostgreSQL catalog inspection is limited to migration up/down verification.

## Acceptance criteria

1. Create an Organization with a stable platform ID.
2. Create root and multi-level child Organization Units.
3. Reject self-parenting and hierarchy cycles.
4. Add one Platform User to one or several Organization Units.
5. Permit at most one active primary membership per Platform User.
6. Reject new active membership when the Organization or Organization Unit is disabled or archived.
7. Preserve historical memberships when a unit is disabled.
8. Distinguish identical external IDs from different sources and reject duplicate source/external-ID pairs.
9. Return root-to-node paths plus ancestor and descendant queries without a graph database.
10. Reject physical deletion while a unit has children, memberships, or external bindings.
11. Verify migration up/down and PostgreSQL integration behavior.
12. Keep all S1-01 regressions passing.

## Hard boundaries

- No Platform Role, Business Role, Casbin policy, or permission decision.
- Keycloak Groups are not the Organization source of truth.
- No Neo4j, ORM, SQLAlchemy, Alembic, or new dependency.
- No Flowable, DSH, purchasing, ticketing, or other business semantics.
- No remote push.

## Result

Status: PASS

### Delivered

- Platform-owned Organizations and Organization Units with UUID identifiers, codes, lifecycle status, sort order, timestamps, and adjacency-list hierarchy.
- Root-to-node path, ancestor, and descendant queries through the OrganizationService interface.
- Cycle and self-parent prevention in both application logic and PostgreSQL constraints/triggers.
- Multi-unit Platform User memberships with status, type, primary flag, effective period, and database-enforced single active primary membership.
- Disabled or archived Organization/Organization Unit fail-closed behavior for new active memberships while historical memberships remain.
- Source-qualified external Organization/Organization Unit bindings with unique source plus external-ID keys.
- Controlled Organization Unit deletion with child, membership, external-binding, and database foreign-key checks.
- FastAPI /v1 contract, in-memory adapter, Psycopg adapter, migration, CI coverage, and task/domain documentation.

### Verification

- uv lock check, Ruff, and strict mypy: PASS.
- Python unit and HTTP contract suite: 21 passed, 4 integration tests skipped when no database URL is supplied.
- Explicit PostgreSQL 16 integration and migration suite: 4 passed.
- S1-01 unit, contract, migration, and PostgreSQL regression tests remain passing.
- Frontend lint, typecheck, Vitest, and production build: PASS.
- S0 validator remains PASS_WITH_LIMITATIONS with its four pre-existing limitations unchanged.
- Main and isolated test Compose configuration: PASS.

### Limitations

- Organization Unit traversal uses the PostgreSQL-backed adjacency-list model and application queries; no graph database or closure table is introduced.
- Physical Organization deletion is intentionally not exposed in V1. Organization Unit deletion is allowed only for an unreferenced leaf; lifecycle disable/archive is preferred.
- Future business-reference tables must add restrictive foreign keys before their owning feature enables Organization Unit deletion paths.
- HR, LDAP, API, and Keycloak Group synchronization are not implemented; external bindings are mapping records only, and PostgreSQL remains authoritative.
- Roles, Casbin policy, and permission decisions remain outside S1-02.
