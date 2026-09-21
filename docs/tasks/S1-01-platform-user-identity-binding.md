# Phase 4 / S1-01 — Platform User + Identity Binding

## Goal

Establish platform-owned Human User identities, external Identity Bindings, distinct Service Identities, PostgreSQL persistence, identity resolution, and a versioned HTTP contract without implementing authorization roles or business semantics.

## Authorized scope

- `platform_users`, `identity_providers`, `identity_bindings`, and `service_identities` data models.
- Stable platform-generated IDs; OIDC `issuer` and `subject` remain binding attributes only.
- Multiple Identity Bindings per Platform User and exact `(issuer, subject)` resolution.
- Enabled/disabled Platform User lifecycle with fail-closed resolution.
- Soft unbinding that preserves the Platform User and historical binding record.
- Domain, application, HTTP, and PostgreSQL adapter seams using supported Psycopg 3 interfaces.
- Parameterized SQL restricted to the platform-owned `platform_identity` schema.
- Unit, HTTP contract, migration rollback, and PostgreSQL integration tests.
- A minimal OIDC `iss`/`sub` fixture; browser login is not rerun.

## Confirmed test seams

1. `IdentityService` is the domain application interface for provider registration, Platform User and Service Identity creation, binding, resolution, lifecycle changes, and unbinding.
2. FastAPI `/v1/*` routes are the HTTP contract interface.
3. `PostgresIdentityRepository` plus `MigrationRunner` is the PostgreSQL adapter seam, verified against PostgreSQL 16 through the same application interface.

Tests assert observable outcomes through these interfaces rather than private methods or table queries, except migration structure checks performed through PostgreSQL catalog interfaces.

## Acceptance criteria

1. A new external identity can bind to a Platform User.
2. A known identity resolves stably to the same Platform User ID.
3. One Platform User can have two Identity Bindings.
4. A duplicate active `(issuer, subject)` binding is rejected.
5. The same subject under different issuers resolves independently.
6. Disabled Platform Users fail closed on new resolution requests and can be re-enabled explicitly.
7. Unbinding preserves the Platform User ID and the historical binding row.
8. Service Identities are a separate model and never resolve as Human Users.
9. Migration up/down is executable and verified.
10. PostgreSQL integration tests pass.
11. No password, refresh token, Keycloak private type, or Keycloak/Flowable private-table access is introduced.

## Hard boundaries

- No Organization, Platform Role, Business Role, Casbin policy, purchasing, ticketing, DSH Core change, or Flowable integration.
- No ORM, SQLAlchemy, Alembic, or `psycopg_pool`.
- No Keycloak `sub` as Platform User ID.
- No remote push.

## Dependency decision

Psycopg 3 with the binary extra is approved solely as the PostgreSQL repository and integration-test driver. It must remain exactly versioned in `pyproject.toml`/`uv.lock`, and downloaded artifact hashes are recorded in the third-party inventory.

## Result

Status: PASS

### Delivered

- Platform-owned UUIDs for Human Platform Users and separately typed Service Identities.
- Identity Providers keyed by exact OIDC issuer and soft-unbindable Identity Bindings keyed by provider plus subject.
- IdentityService application interface, in-memory test adapter, Psycopg PostgreSQL adapter, and FastAPI /v1 contract.
- Enabled/disabled lifecycle for Platform Users and Service Identities; disabled Platform Users fail closed during identity resolution.
- Platform-only SQL migration with verified up/down behavior.
- Exact Psycopg 3.3.6 lock plus recorded hashes for the downloaded pure-Python and Windows CPython 3.12 binary wheels.

### Verification

- uv lock check, Ruff, and strict mypy: PASS.
- Python unit and HTTP contract suite: 13 passed, 2 integration tests skipped when no database URL is supplied.
- Explicit PostgreSQL 16 integration suite: 2 passed.
- Frontend lint, typecheck, Vitest, and production build: PASS.
- S0 validator: PASS_WITH_LIMITATIONS with the four pre-existing S0 limitations unchanged.
- Main and S1 test Compose configuration: PASS.

### Limitations

- Browser login was not rerun; the approved minimal OIDC claims fixture covers issuer/subject mapping.
- Authorization decisions are intentionally absent because Platform Role, Business Role, and Casbin work begins only in later authorized tasks.
- The down migration drops only the platform_identity schema and is exercised only against an isolated disposable test database.
