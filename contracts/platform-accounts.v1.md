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

Request: `{name, username, phone, email|null, password}` (`extra=forbid`).
`username` must match `^[a-z0-9][a-z0-9._@-]{0,254}$`; `admin` is reserved.
Password: 8–128 characters, no control characters, non-temporary.

Response: `{platform_user_id, username, binding_id}`.

Operation mapping: `create platform_user` (middleware); the service additionally
requires `create identity_binding`, then exact-target `update platform_user_profile`
on the newly created Platform User. Profile has no collection-level authority;
built-in installation administrators satisfy the profile check through
`installation_admin/access` once the Human target exists.

Behavior: validates the human profile, rejects an existing Keycloak username
before any write, creates the Keycloak user (attribute `platform_managed=["true"]`),
then in one platform transaction creates the Platform User, binds
`(trusted issuer, subject)`, authorizes profile update on that user id and stores
profile revision 0. If the platform transaction fails after Keycloak creation the
result is `409 account_binding_unconfirmed`; there is no automatic retry and no
Keycloak delete — recovery is `POST .../account/link`.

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
