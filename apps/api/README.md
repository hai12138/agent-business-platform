# Platform API

The FastAPI process exposes the S0 health check and the S1-01 platform identity contract under /v1.

Set PLATFORM_DATABASE_URL to the platform-owned PostgreSQL database after applying the reviewed SQL migration. The application opens Psycopg 3 connections on demand and does not access Keycloak or Flowable databases.

The identity contract supports Identity Provider registration, Platform User and Service Identity creation/lifecycle, Identity Binding/unbinding, and exact OIDC (iss, sub) resolution. It never accepts passwords or refresh tokens.

The S1-02 organization contract adds platform-owned Organizations, Organization Unit hierarchies, Platform User memberships, source-qualified external bindings, hierarchy queries, lifecycle changes, and controlled leaf deletion. PostgreSQL remains the authoritative source; Keycloak Groups are not organization master data.

S1-03 adds explicit Platform Role and Business Role catalogs and Human Platform User assignments.
Apply `0003_role_catalog.up.sql` after the existing S1 migrations. See
`contracts/role-catalog.v1.md` for routes, lifecycle, history and rollback semantics. All role writes
atomically record pending events in `platform_role.outbox`; dispatcher/consumers are deferred under
approved CR-S1-03-001 option A. No new dependency, ORM or permission evaluation is included.

## S1-04/05 access-control boundary

The historical S1-03 catalog alone was not authorization. The current production entry point,
`agent_platform_api.main:app`, now protects every `/v1` request with supported Keycloak token
introspection, current platform binding resolution and the platform Authorization Application.
Missing/invalid configuration or unavailable required facts fail closed. `/health` and API
documentation remain public. No environment option disables authorization. The `create_app`
service-contract composition exists to preserve the unchanged isolated S1-01/02/03 regression
seams; do not expose it as an unprotected production factory.

Apply migration 0004 before deploying. See
[configuration and explicit operator initialization](agent_platform_api/authorization/CONFIGURATION.md) and
[Access Control v1](../../contracts/access-control.v1.md). The operator must explicitly nominate
an existing enabled Human bound to the same trusted issuer as production; this task has not
initialized a real customer installation. No initial user or grant is inferred from a login.

AuthorizationService → engine port → Casbin adapter keeps provider/engine types out of the
domain. Parameterized Psycopg repositories borrow one request transaction for current-fact
checks, row-scoped reads, mutation, audit and Outbox. Responses wait for commit, including
last-administrator guards. Failed commands roll back business changes and retain a safe DENY
audit when audit storage is available; unavailable audit storage never permits a success.
Policy material is cached only by its checked database version; decisions and principal facts
are not cached. No new broker, ORM, pool or policy middleware was added.

Tests require the explicitly isolated PostgreSQL configuration in `infra/compose.s1-test.yaml`.
Set `S1_TEST_DATABASE_URL` to that disposable instance, then run the complete `pytest apps/api/tests
tests` suite. New integration fixtures refuse any other host/port/database/user. CI starts this
database before the full regression run, and still runs its integration test gate separately.
Missing database configuration is not counted as a successful integration check. External
Keycloak deployment, TLS/client secret provisioning and production load qualification remain
deployment gates, not implied by synthetic local fixtures.
