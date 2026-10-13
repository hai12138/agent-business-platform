# Temporary local Platform development access v1

Authority: the Human's 2026-10-13 instruction to defer platform page/function permission
allocation until the platform works. See the approved
[temporary baseline](../docs/baseline/TEMPORARY_PLATFORM_ACCESS.md).

`PlatformAccessMode` is a server composition value with exactly `enforced` (default)
and `development_platform_access`. It is not an HTTP request field, environment setting,
stored permission, account attribute or supplier execution permit.

In explicit local development composition, AuthorizationService first checks the same
authoritative invariants as enforced mode. For a valid enabled Human and a known
Platform action on a non-PROD resource it returns ALLOW, including when a Platform
role/menu rule denies or no grant exists. No role or policy data is changed. Business
Runtime and Service-principal decisions remain governed by the original evaluator;
actual PROD resources return DENY with `development_prod_forbidden` in this mode.

Successful development decisions preserve the existing public response shape and set
`decision_code=development_platform_access`. Existing subject/action/resource,
policy_version, trace_id, timestamp and audit behavior remain. A mode value in a
`POST /v1/access/decisions` body is an unknown field and remains 422. The session DTO
does not claim that the Human has acquired a permanent administrator grant.

`create_production_app` always constructs enforced access and rejects an injected
development service. `create_development_app(development_platform_access=True)` is
the separate explicit local composition; missing/false activation, unavailable identity
configuration and PROD installation are rejected before building its service graph.
`configured_server` defaults to enforced and selects development only when its explicit
Boolean argument is true. The local CLI forwards `--development-platform-access` only
with `--local-state`, retaining current startup and target checks. No browser or
environment variable can switch an existing process.
The capability service composition accepts an optional trusted evaluator; default
construction remains enforced. The explicit development API graph passes its same
evaluator to capability services so Platform catalog/discovery/test actions follow
the common decision, while their Business/service-principal and egress guards persist.
The separate discovery and capability-test worker CLIs default to enforced access.
Each accepts the explicit `--development-platform-access` flag with valid non-PROD
installation configuration, then uses the same development evaluator on the stored
Human actor's current facts. Missing configuration or PROD activation fails before
constructing/dispatching the capability graph. No API flag, environment variable or
queued request enables another process. Independent execution/egress checks remain;
Business operation workers stay enforced. Offline tests mock the queue and providers;
no running worker or live background success is claimed.

Identity/login, domain-owned owner checks, credential binding/decryption/reveal checks,
current model/egress/admission, budget/attempt reservation, idempotency, explicit Human
confirmation, immutable history and audit are unchanged. RBAC suspension neither
creates a budget nor certifies connectivity, changes unknown results, activates business
execution or supplies missing functionality. The original 403/503 and other errors
continue to be returned where those independent conditions fail.

Frontend uses the existing session and decision APIs; no layout, navigation, route,
capability or token-storage contract changes. Removing the startup flag returns to the
existing policy evaluation without a schema or data migration. Live loading/restart,
real permissions, quota changes and paid calls are outside this offline implementation.
