# Access-control composition and operator initialization

Production composition reads only explicit environment configuration:

- `PLATFORM_DATABASE_URL`: the platform-owned PostgreSQL database, with explicit host, database
  and user. Use the deployment secret mechanism; do not commit or pass credentials as CLI options.
- `KEYCLOAK_ISSUER`: exact trusted HTTPS realm issuer. The introspection endpoint is derived from
  this issuer; callers cannot override it.
- `KEYCLOAK_AUDIENCE`: expected access-token audience.
- `KEYCLOAK_INTROSPECTION_CLIENT_ID` and `KEYCLOAK_INTROSPECTION_CLIENT_SECRET`: confidential
  introspection-client credentials, read only by the production authentication adapter.
- `KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS`: optional positive timeout, at most 30 seconds,
  default 5.
- `PLATFORM_AUTHORIZATION_ENVIRONMENT`: optional nonblank environment, default `default`,
  at most 64 characters with no surrounding whitespace. Initialization and runtime must agree.

`build_access_application_from_environment()` opens no database or identity-provider connection
and initializes no authority. Missing/invalid configuration returns `None`, so protected access
remains unavailable. There is no environment switch that disables authorization or enables HTTP
introspection in the production factory.

Only an explicitly authorized installation operator may run the local initialization command,
from `apps/api`, after reviewing the target environment and the nominated existing Human user:

```text
python -m agent_platform_api.authorization.bootstrap --platform-user-id <existing-platform-user-uuid>
```

The command requires the database, exact trusted issuer and environment above; it does not need
or acquire the nominee's password, token or refresh token. The Human must be enabled and have an
active platform binding to an enabled provider with that exact trusted issuer. No email, first
login, Keycloak role or Service identity can nominate itself.

The repository atomically grants only the approved bounded administrative action set once,
records durable audit/Outbox evidence, and persists the trusted issuer/environment. Repeated runs
cannot add another administrator. No HTTP bootstrap exists. This implementation does not itself
authorize an operator to initialize a real installation.

Exit status is 0 for confirmed completion, 2 for invalid invocation/configuration, and 1 for a
refused or unconfirmed database operation. A transport failure can leave commit acknowledgement
uncertain: inspect persisted initialization state through an authorized operator procedure before
retrying. Error output deliberately excludes supplied arguments, DSNs and credentials. External
IdP outages or account deletion do not reopen initialization; emergency recovery needs separate
approval. Production rollback must retain history and maintain enforcement or stop protected APIs.
