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

These are administrative catalog contracts, not production authorization enforcement. Do not expose
them to untrusted callers or Business AI until the later authentication/authorization integration.
Frontend preview repositories are unchanged and do not become real authorization clients in S1-03.
