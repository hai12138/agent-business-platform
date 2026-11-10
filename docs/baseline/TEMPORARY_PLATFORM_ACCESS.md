# Temporary development access exception

## Narrow later exception — 2026-10-23

Approved [CR-K01-BPP-001 A–F](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md) excludes
the new `business_policy_management/read/create/update/disable/enable` actions from automatic
development permits. They always require the independent explicit Business-targeted authority in
[Access Control](ACCESS_CONTROL_BASELINE.md), including current DENY checks. All other resources
retain the rules below. This is a documented boundary; its implementation has not started.

Approved by the Human on 2026-10-13: temporarily stop restricting platform pages and
functions by allocated Platform permissions; finish the working platform before
dividing those permissions. This is the explicit temporary P0 exception to the normal
Platform RBAC/menu rules. It does not redefine production permissions or erase policies.
The active execution record is [S6 offline integration](../tasks/S6-dsh-platform-offline-integration-20261013.md).

## Scope

An explicitly selected local development composition may allow an authenticated,
enabled Human's known Platform actions without evaluating Platform role, scope and
menu grants or their explicit DENY policies. All entries in the existing Platform
action catalog are covered, including all existing primary menus and installation
administration. Existing policies are preserved for later enforced mode.

The common AuthorizationService performs identity/resource invariants first. Unknown
actions, missing facts, disabled principals and invalid contexts remain denied.
Credential custodian identity is a storage fact, not an authorization input
(A9: 凭据由登记保管人记录、按操作人角色授权；保管人不构成授权；后台执行以发起人授权；
不提供明文查看). The environment from the current installation/resource is
preserved: ordinary menu access is not hardcoded to the model's TEST environment.
Actual PROD resources are refused by development mode. Service principals gain no
new authority; Business Runtime and Human Task rules retain normal enforcement.

Authentication, current platform identity, trusted issuer, owner checks in domain
services, exact resource/revision relationships, secret validity, model admission,
egress, budgets, idempotency, lifecycle, confirmation and audit remain active.
Suspending RBAC is not permission to open a provider window, change real account
grants, send a model request, or bypass a missing capability or real error.

## Composition and frontend

Default mode is `enforced`. The local startup CLI accepts the explicit
`--development-platform-access` flag only with `--local-state`; it carries the flag
to its existing isolated child. Existing startup/TLS/target requirements remain.
The child selects a separate development factory before building the service graph.
Capability discovery/catalog/test services inherit the same explicit development
evaluator; their Business Runtime, service-identity and egress checks remain active.
Separately launched discovery and capability test worker CLIs accept the same explicit
flag; each defaults to enforced access and rejects development activation when its
installation configuration is unavailable or PROD. They recheck the stored Human
actor against current directory facts. An API flag does not automatically start or
configure a worker; each process must be configured explicitly. Business operation
workers retain enforced access. This task does not start workers or claim live
background flows have passed.
The production factory accepts no development flag and rejects a development
authorization service. No environment variable, browser request, role name or stored
policy enables this mode. No schema, account, role, policy or assignment is modified.

Frontend login and current decision requests stay in place. Existing menus and action
guards consume the backend decision. No browser-only allow override, swallowed 403,
Mock fallback, Figma/navigation change or unsupported-action success is introduced.
The decision carries `development_platform_access` as its audit code with the real
subject, operation, resource, policy version, trace and timestamp.

## Verification and exit

Offline tests cover the actual Platform catalog and MENU_ACTIONS, strict-mode fallback,
identity/resource invariants, Business Runtime, authenticated session/menu HTTP decisions,
audit linkage, caller-supplied mode rejection, production factory rejection and explicit
CLI forwarding, actual capability composition and mocked worker queue dispatch. They use fabricated
identities and in-memory stores, no database,
Keycloak, TLS listener or provider requests. They do not prove live page/browser behavior
or persistence. Actual results belong in the active task record.

Activation in a running service has not been performed or authorized by this code task.
To leave the mode, remove the explicit local flag on a separately authorized next
startup and use the default enforced composition. The retained policies then apply
again; there is no data/grant rollback. Code rollback uses a scoped compensating change
to this task's files, keeping existing facts, audits and policies. Do not reset/clean,
alter protected W04 work or deploy the entire development tree.
