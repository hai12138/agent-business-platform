# Role Catalog HTTP Contract — v1

The executable OpenAPI contract is emitted by FastAPI `/openapi.json` from
`apps/api/agent_platform_api/role/api.py`. Public Service/Repository and HTTP tests verify the
behavior below. The identity and organization contracts are unchanged.

## Ownership and scope

Platform Role and Business Role are separate typed models, services, repositories and tables.
Shared record fields and internal implementation helpers do not merge the catalogs. Business Role
is enterprise-global in the independently deployed customer installation; there is no Business,
Organization, data-scope or permission-policy owner column. Business AI is not wired to role-create
commands. Discovering/proposing an existing role is not creating or assigning one.

This is a catalog/assignment contract, **not authorization enforcement**. Its responses confer no
permission, and no Casbin, Business Permission Policy, approval, menu or resource decision endpoint
exists. These administrative endpoints must not be exposed as a production authorization surface
or to Business AI before the later authentication/authorization boundary is integrated. No new
actor-grant semantics or shared-secret mechanism is invented here.

## Endpoints

Every row exists separately with `catalog = platform-roles` and `catalog = business-roles`;
these are explicit routes, not a client-supplied arbitrary catalog/table selector.

| Method | Path under `/v1` | Result |
| --- | --- | --- |
| POST | `/{catalog}` | Create active role; 201 |
| GET | `/{catalog}` | Catalog list including disabled entries; 200 |
| GET | `/{catalog}/{role_id}` | Role detail; 200 or 404 |
| PATCH | `/{catalog}/{role_id}/lifecycle` | Explicit active/disabled transition; 200 |
| DELETE | `/{catalog}/{role_id}` | Physical deletion denied; 409 (404 if absent) |
| POST | `/{catalog}/{role_id}/assignments` | Assign Human Platform User; 201 |
| GET | `/{catalog}/{role_id}/assignments` | Complete active and revoked history; 200 |
| DELETE | `/{catalog}/{role_id}/assignments/{assignment_id}` | Revoke, returning retained record; 200 |
| GET | `/platform-users/{platform_user_id}/platform-roles` | Platform Roles with active assignments |
| GET | `/platform-users/{platform_user_id}/business-roles` | Business Roles with active assignments |
| GET | `/platform-users/{platform_user_id}/platform-role-assignments` | User's complete Platform Role assignment history |
| GET | `/platform-users/{platform_user_id}/business-role-assignments` | User's complete Business Role assignment history |

Create body: `code`, `name`, optional `description` (default empty). Lifecycle body: `status`.
Assignment body: only `platform_user_id` (UUID). Extra fields, including permissions, Business ID,
IdP subject and data scope, are rejected with 422. Code/name are trimmed; blank values, NUL and
overlength metadata are rejected. Maximum lengths: code 128, name 200, description 2000.

Role response: `id`, `role_kind` (`platform` or `business`), `code`, `name`, `description`, `status`,
`created_at`, `updated_at`. Assignment response: `id`, `role_kind`, `platform_user_id`, `role_id`,
`status`, `created_at`, `updated_at`, `revoked_at` (nullable). IDs are platform-generated UUIDs;
timestamps include timezone. Role code is case-sensitive and unique within its catalog, including
disabled entries. Same names/codes across catalogs never imply the same role.

## Assignment and lifecycle rules

- One Human Platform User may have multiple roles in either catalog; multiple users may share a role.
- Assignment targets the stable Platform User ID, never IdP subject, phone or Service Identity ID.
- A partial unique index forbids duplicate active `(platform_user_id, role_id)` assignments.
- New assignments require a currently active role and enabled Human Platform User. PostgreSQL
  checks both within the insert transaction and locks their rows against concurrent lifecycle writes.
- Disabled role and duplicate active assignment: 409. Disabled target Platform User: 403.
  Unknown human user/role, foreign-catalog role, mismatched role/assignment path: 404.
- Revoke is terminal for that assignment ID. It records disabled status and `revoked_at`; repeated
  revoke returns the same record without another event. Reassignment creates a new assignment ID.
- Setting the same role status is idempotent and does not add an event. Disabling a role/user does
  not delete or rewrite old assignments. Re-enabling a role does not reactivate revoked assignments.
- Physical deletion is denied for all roles, even unused ones. Assignments cannot be deleted or
  retargeted. This prevents unknown future references from being treated as safe to erase.
- User-role queries return **catalog facts for active assignment records**, including a role's
  current disabled status where applicable. They do not filter into or calculate effective rights.
  User-assignment history remains readable for disabled users; an unknown user has an empty list.
- Lists are deterministic and currently unpaginated. They are not a consistent authorization
  snapshot; later enforcement must recheck current authoritative state in its own contract.
- Missing configured PostgreSQL services return 503; production does not fall back to an in-memory
  catalog. Error responses do not expose SQL, connection strings or provider-private types.

## Transactional Outbox — approved option A

Each committed create/lifecycle/assign/revoke change writes a role-owned Outbox record in the same
PostgreSQL transaction. Failure of either side rolls back both. Rejected/no-op commands emit none.
Records carry a stable event UUID, aggregate type/ID, role ID, optional Platform User ID, event type,
status and timestamp. Event types are `created`, `lifecycle_changed`, `assigned`, `revoked`.

`Repository.list_outbox_events()` is a diagnostic public readback seam, not an HTTP endpoint,
committed consumer protocol or dispatch cursor. All records remain pending. There is no dispatcher,
delivery claim, consumer, Casbin synchronization or permission JSON. See the approved staged
exception in the Architecture Baseline and `docs/tasks/OUTBOX-follow-up.md`.

## Migration and compatibility

`0003_role_catalog.up.sql` adds only `platform_role`: two catalogs, two assignment tables and Outbox,
with restrictive foreign keys to `platform_identity.platform_users`. It neither alters nor reads
Keycloak/Flowable private schemas. Apply after the existing Identity migration; applying after S1-02
is the tested baseline order. Existing APIs and tables are unchanged.

`0003_role_catalog.down.sql` is a destructive **isolated-test reset**, not a production rollback.
It drops only explicitly named role objects, without CASCADE; a future external foreign-key
dependency blocks and rolls back the whole down transaction. Tests prove up/down/up and preservation
of pre-existing users, units and memberships, including failure of a referenced rollback.

Production rollback means stop role writes/disable these routes or return to the previous compatible
application version while retaining role, assignment and pending Outbox data. Do not run down against
production. A future dispatcher migration must preserve and reconcile pending events.
