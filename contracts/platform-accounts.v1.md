# Platform Accounts v1 — CR-PLATFORM-SIMPLIFY-001 A2/A3

Platform-managed login accounts: the platform creates and administers Keycloak
users through a dedicated confidential service account
(`PLATFORM_IDENTITY_ADMIN_FILE`, private 0600 JSON; `enabled`, `issuer`,
`client_id`, `client_secret`; issuer must equal the trusted issuer and the client
must differ from the introspection and account-label clients). Missing or invalid
configuration disables the feature; it is never a crash or bypass.

All routes run inside the existing authenticated request context and map to
existing authorization operations; no new permission model is introduced.
Passwords are `SecretStr`, forwarded to Keycloak once in memory, never journaled,
logged, audited or echoed. `POST /v1/people` and
`PUT /v1/platform-users/{id}/account/password` are credential-private paths:
request bodies are size-limited and error bodies contain only `code`.

## Routes

### `POST /v1/people` → 201

Request: exactly one of two mutually exclusive modes (`extra=forbid`):

- Create login: `{name, username, phone, email|null, password}`.
- Link existing login: `{name, username, phone, email|null, existing_username}`.

`username` must match `^[a-z0-9][a-z0-9._@-]{0,254}$`; `admin` is reserved for
create-login mode only. Password: 8–128 characters, no control characters,
non-temporary. `existing_username` resolves an exact existing Keycloak login
(service-account rows ignored); the subject must not already be bound.

Response: `{platform_user_id, username, binding_id}` (`username` is the login
name: the created username, or `existing_username` in link mode).

Operation mapping: `create platform_user` (middleware); the service additionally
requires `create identity_binding` and `assign platform_role_assignment` on the
active `installation_super_admin` role **before any Keycloak call**, then
exact-target `update platform_user_profile` on the newly created Platform User.
Profile has no collection-level authority; built-in installation administrators
satisfy the profile check through `installation_admin/access` once the Human
target exists. The role assignment reuses `PlatformRoleService.assign_user` and
its database eligibility guards; a missing/inactive role fails with
`409 account_role_unavailable` before any Keycloak write.

Behavior: validates the human profile, then in one platform transaction creates
the Platform User, binds `(trusted issuer, subject)`, authorizes profile update
on that user id, stores profile revision 0 and assigns
`installation_super_admin`. Create-login mode first rejects an existing
Keycloak username and creates the Keycloak user (attribute
`platform_managed=["true"]`, `firstName`/`lastName` split from the platform
name, `email` and `emailVerified=false` when an email is given); link mode
performs no Keycloak write. If the
platform transaction fails after Keycloak creation the result is
`409 account_binding_unconfirmed`; there is no automatic retry and no Keycloak
delete — recovery is `POST .../account/link`. The standalone
`POST /v1/platform-users/{id}/account/link` route is unchanged and grants no
role.

### `GET /v1/people` → 200

Query: `query` (≤256 chars, case-insensitive match on profile name, username
and phone), `status` (`enabled`|`disabled`), `limit` (1–100, default 20),
`offset` (0–10000, default 0).

Response: `{items:[{platform_user_id, name|null, username|null, phone|null,
email|null, status, created_at, organizations:[{organization_unit_id,
unit_name, organization_name, is_primary}]}], total, limit, offset}` ordered by
`created_at` descending then id. Rows are human Platform Users left-joined with
their current profile; profile fields are null when no profile exists or when
the actor may not `read platform_user_profile` on that row. `organizations`
lists the person's active memberships (primary first, then unit name) joined
to unit and organization names, fetched in one batched read for the returned
page; it is `[]` unless the actor may `read organization_membership` targeted
at that platform user — the same operation the
`GET /v1/platform-users/{id}/organization-memberships` route requires.
`total` counts the authorized, filtered set before paging.

Operation mapping: authenticated route; the service admits the query through
the same filtered-query machinery as `GET /v1/platform-users` and keeps only
rows where `read platform_user` is allowed, applying `query`/`status` filters
after authorization.

### `GET /v1/platform-users/{id}/account` → 200

Response: `{platform_user_id, username|null, enabled|null, binding_id|null,
managed, available}`. `available=false` (with null `username`/`enabled`) when the
identity administrator is not configured or cannot answer; reads never fail the
page for provider outage. `managed` reports the Keycloak `platform_managed`
attribute.

Operation mapping: `read platform_user` on `{id}`.

### `PUT /v1/platform-users/{id}/account/password` → 204

Request: `{password}`. Requires an enabled trusted-issuer binding; resets the
Keycloak credential non-temporary. Operation mapping: `update platform_user` on
`{id}`.

### `PUT /v1/platform-users/{id}/account/status` → 200

Request: `{enabled}`. Platform status is authoritative: the same access-checked
lifecycle path as `PATCH /v1/platform-users/{id}` (including last-administrator
protection) runs first; Keycloak `enabled` is then synchronized best-effort.
Response: `{status, keycloak_synced}`.

Operation mapping: `update platform_user` on `{id}` with
`administrative_lifecycle`, identical to the PATCH lifecycle route.

### `POST /v1/platform-users/{id}/account/link` → 201

Request: `{username}`. Resolves the exact Keycloak username to its subject
(service-account rows ignored) and binds it to the platform user through the
existing `bind_identity` uniqueness/conflict rules. Not found →
`404 account_not_found`. Operation mapping: `create identity_binding` targeted at
the platform user, identical to the existing identity-bindings route.

Response: existing `IdentityBindingResponse` shape.

## Errors

Bodies contain only `code`:

| Status | Code | Meaning |
| ------ | ---- | ------- |
| 401 | `authentication_required` | Existing bearer/session failure (unchanged). |
| 403 | `access_denied` | Existing authorization denial (unchanged). |
| 404 | `account_not_found` | Unknown platform user, missing enabled trusted-issuer binding, or unknown Keycloak username on link/reset. |
| 409 | `account_username_exists` | Username already exists in Keycloak, reserved `admin`, or identity uniqueness conflict. |
| 409 | `account_binding_unconfirmed` | Keycloak user created but the platform transaction did not confirm; use link-existing to recover. |
| 409 | `account_role_unavailable` | The active `installation_super_admin` role is missing; no Keycloak write was performed. |
| 409 | `last_administrator` | Existing last-administrator protection on status changes (unchanged). |
| 422 | `invalid_request` | Profile/username/password validation failure. |
| 503 | `identity_admin_unavailable` | Identity administrator not configured or unable to answer (transport, TLS, non-expected status, malformed response). |

Provider response bodies, tokens, credentials, subjects, issuers and database
exceptions never appear in responses, logs or error text.

## Identity matching rule

Bindings remain `(provider, issuer, subject)` → unique Platform User. Accounts
are matched by exact Keycloak subject only; email, display name and similar
attributes are never used to merge identities.

## Built-in administrator

`admin` is the single built-in account with documented initial password
`admin123`, non-temporary, no required actions. On an uninitialized installation
the API startup hook runs the initializer once (idempotent, journaled); on an
already-initialized installation the operator command
`python -m agent_platform_api.accounts.builtin_admin` creates or confirms it and
assigns the existing active `installation_super_admin` role. Self-service
password change is not provided; administrators reset passwords, including
their own.

## Deployment requirements

The Keycloak realm's declarative user profile must declare the attributes
`platform_managed`, `platform_builtin_admin` and `platform_setup_id` with
`view`/`edit` permission `admin`, not required and not multivalued. Realms
whose user profile strips undeclared attributes reject account creation at
the attribute read-back check (`account_create_unconfirmed`); this is a
realm-configuration prerequisite, not a runtime fallback.

Platform-created accounts carry `firstName`/`lastName` derived from the
platform name and `email` with `emailVerified=false` when an email is given;
no required actions are set. The realm user profile must not require
`email`, `firstName` or `lastName` for users, otherwise first login prompts
for values the platform never collected.

## 组织归属写入

Memberships are history-preserving: nothing is deleted; an ended membership stays readable as
`status=inactive` with `effective_to`. All routes return an `OrganizationMembership`
(`id, platform_user_id, organization_unit_id, membership_type, status, is_primary, effective_from,
effective_to, created_at, updated_at`). Unknown membership → 404 `organization_not_found`.

| Route | Body | Success | Operation mapping |
| --- | --- | --- | --- |
| `POST /v1/organization-memberships` | `{platform_user_id, organization_unit_id, membership_type, is_primary}` | 201 the new active membership | `create organization_membership` on the target `organization_unit` |
| `POST /v1/organization-memberships/{id}/end` | `{}` | 200 the ended membership (`inactive`, `effective_to=now`) | `update organization_membership` on `{id}` |
| `POST /v1/organization-memberships/{id}/transfer` | `{organization_unit_id}` | 201 the **new** active membership; the old one is ended in the same transaction and the new one keeps `membership_type` and `is_primary` | `update` on `{id}` + `create organization_membership` on the target unit |
| `POST /v1/organization-memberships/{id}/primary` | `{replaces_primary_membership_id: uuid \| null}` | 200 the promoted membership; the current primary is demoted in the same transaction | `update` on `{id}` + (when not null) `update` on `replaces_primary_membership_id` |

Errors (409, `{"code", "detail"}`):

- `membership_not_active` — `end`, `transfer` or `primary` on an inactive membership.
- `primary_membership_changed` — `replaces_primary_membership_id` differs from the person's current
  active primary (null when there is none).
- `organization_conflict` — same unit, target unit or organization not enabled, active membership
  in the target already exists, the membership is already primary, or a second active primary.

Ending a primary membership leaves the person without a primary (allowed). Each write emits the
existing platform fact for the changed membership rows.

## 人员删除

`DELETE /v1/platform-users/{id}` logically deletes a human: `platform_users.status` becomes `deleted`
(terminal, never an enabled principal; login and identity resolution fail like a disabled user).
Authorization: `update platform_user` with `administrative_lifecycle=true` (same as disable).

Response 200: `{status: "deleted", keycloak_synced, ended_memberships, revoked_business_roles,
revoked_platform_roles}`. In one platform transaction the status changes, every active organization
membership is ended (`inactive`, `effective_to=now`) and every active business-role and platform-role
assignment is revoked (`disabled`, `revoked_at`). After commit the Keycloak account is disabled
(never deleted); failure yields `keycloak_synced=false`. Identity bindings stay as history.

409 `{code}`: `cannot_delete_self`; `last_installation_admin`; `person_has_open_tasks` (body also
carries `open_tasks`; rule: human tasks in `unclaimed|assigned|in_progress|intervention_required` where
the person is in `candidate_ids` or is an `active` task participant); `person_already_deleted`.
`GET /v1/people` hides `deleted` unless `status=deleted`. `PATCH /v1/platform-users/{id}` accepts only
`enabled|disabled`.

## 组织与部门移除

`POST /v1/organization-units/{id}/remove` (`delete organization_unit`) → 200 `{outcome}`.
409 `unit_has_children` (any non-archived child unit), `unit_has_active_members`. Otherwise a unit
that never had children, members or external bindings is hard-deleted (`deleted`); any other becomes
`archived`.

`POST /v1/organizations/{id}/remove` (`update organization`) → 200 `{outcome}`. 409
`organization_has_units` (any non-archived unit). An organization with no units and no external
bindings is hard-deleted, otherwise archived. `DELETE /v1/organization-units/{id}` is unchanged.

