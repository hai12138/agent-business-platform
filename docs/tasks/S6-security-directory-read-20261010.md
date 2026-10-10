# S6 — bounded security directory reads

**Superseded pagination evidence:** independent review after `a617a02` confirmed that
source-window continuation leaks rejected-row position/count. The original passing tests
below did not establish that privacy property. Do not release that pagination design.
The correction and replacement contract are tracked in
`S6-security-directory-authorized-pagination-20261010.md`.

Status: **PASS_WITH_LIMITATIONS** for the independent module and isolated tests;
production composition and UI acceptance belong to the integration owner. Baseline
`6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`, task branch
`codex/security-granular-20261010`. The integration owner creates the separate backend
checkpoint; its fixed SHA belongs in the handoff.

## Authority and ownership

The Human delegated completion of existing organization/security pages, including
necessary Identity Provider, Human Binding, Organization and Unit reads, with isolated
synthetic testing. `V1-reuse-first-execution-plan.md` lines 30–36 authorizes ordinary
interface/data designs inside existing product scope and supersedes repeated technical
CR approval questions. This record executes the bounded A1+A2 design from
`CR-S6-UI-READ-001-security-directories.md`; the proposal's old unapproved status alone
does not override that later relayed authority. No new permission or real grant follows.

Sources: AGENTS, baseline README, CONTEXT, protected PROJECT_STATUS (historical),
Product/Domain/Architecture/Access/UI/Frozen UI/V1 DoD/Execution baselines, ADR 0003/0004,
the access-control contract, frontend Figma map and Access Control integration record,
the above CR and V1 plan, and S6 role/environment review. P0 > P1 > P2 > P3 > P4 > P5.
The worktree was clean at entry; subsequent role/UI files belong to other workers and
were not edited or staged. No main-checkout, existing schema, fixture, lock or baseline
file was changed. No real credentials, identity state, permission, provider call or
external service was used.

Owned implementation: new `security_directory/{api,http,service,repository,__init__}.py`,
`persistence/security_directory_repository.py`, and three dedicated test files.
Shared `main.py`, `authorization/http.py`, contracts and App wiring are integration
owner files. This module intentionally does not self-register or install a bypass.

## Exact interface and behavior

All four GETs return the closed `{items, next_offset}` shape, wrapping existing DTOs:

| GET | Rows | Current authority |
| --- | --- | --- |
| `/v1/identity-providers` | IdentityProviderResponse | filtered `identity_provider/read`, then actual provider ID per row |
| `/v1/platform-users/{user_id}/identity-bindings` | IdentityBindingResponse | typed Human `platform_user/read`, then filtered `identity_binding/read`, then actual binding ID per row |
| `/v1/organizations` | OrganizationResponse | filtered `organization/read`, then actual Organization ID per row |
| `/v1/organizations/{organization_id}/units` | OrganizationUnitResponse, roots only | actual `organization/read`, then filtered `organization_unit/read`, then actual Unit ID per row |

Query input admits only single-valued ASCII-decimal `limit` (1–100, default 50) and
`offset` (0–10000, default 0); numeric encodings are at most five characters. Unknown,
repeated, signed, blank, fractional or out-of-range values return 422. IDs are UUIDs.
No owner, selected Organization, role, environment or raw claim input is accepted.

Ordering is by stable UUID. Exactly one source window of at most `limit` rows is
loaded; denied rows are never replaced by scanning further. A full source window
returns `offset + limit`; a shorter window returns null. An authorized empty page
with a continuation is not end-of-data. Full final windows may require one empty
follow-up to establish end-of-data. There is no total or aggregate metadata.

The source continuation can exceed 10000 (maximum 10100). This is the machine-readable
bounded-query horizon: a client must display that the directory is incomplete and
disable continuation beyond the supported window. It must not replace that value
with null, call the next window, or claim a complete directory. This resolves the
proposal's upper-offset ambiguity without an additional response field.

The service is called under the existing `AccessMiddleware.authenticated` transaction.
It reuses `AccessApplication.require_query` and each actual row's current decision;
the PostgreSQL repository reuses `platform_connection` and its security latch. Parent
permission never grants a child. Human and Service parents remain disjoint. Wrong
parent/nonroot rows and unordered/duplicate/oversized source windows fail closed.
Disabled/history rows remain inspectable only under existing read policy semantics.
GETs produce ordinary decision audit evidence, with no domain write, grant or Outbox
event. No password, token, credential reference, provider claim or profile attribute
is selected or exposed.

Identity metadata responses require `Cache-Control: no-store` and `Pragma: no-cache`,
including authentication, authorization, query-validation and unavailable-service errors.
The dedicated `is_directory_read` classifier is independent of credential classification.
The shared header branch must include that classifier without changing the existing
credential-only request-body limits or error redaction. The dedicated send wrapper is
used to test that header behavior through the actual middleware before shared assembly.

No custom identity engine, provider-admin integration, dependency or migration was
needed. Alternatives considered were adding collection methods to all existing S1
repositories, or a dedicated read adapter; the latter keeps shared mutation protocols
unchanged and makes ownership and rollback explicit. Existing primary/parent indexes
are reused; no large-directory capacity or EXPLAIN acceptance is claimed.

## Required shared composition

1. Import/include `security_directory.api.router` in the existing application.
2. Under the existing `access_application is not None` and configured database branch,
   set `application.state.security_directory = SecurityDirectory(access_application,
   PostgresSecurityDirectoryRepository(database_url))`.
3. Add only the four exact GET patterns to `authorization/http.py` as `_Route(None)`;
   parse parent UUIDs. Authentication, transaction, auditing and response buffering
   remain in that middleware; the directory service owns current read authorization.
   Other paths/methods retain existing deny behavior.
4. Import `is_directory_read` from `security_directory.http` and extend only the header
   branch to `private or is_directory_read(scope.get("method", ""), path)`. Merge with
   other independently owned header-only categories as an OR; retain `private` alone
   for credential body limits and private error redaction. Do not also wrap send in
   production, as that would duplicate the header branch. No source-rule conflict exists;
   this is the integration owner's revised composition instruction.
5. Add the above query/page/target rules to the access contract and route the existing
   formal pages to the typed frontend implementation, retaining partial states.

An exact proposed unified diff is delivered outside the repository as
`security-directory-integration.patch`. It is not applied by this subtask.

## Validation

- **69 dedicated tests PASS**, including 60 service/HTTP cases, six DB-target refusal
  cases and three actual PostgreSQL tests on a separate loopback port 55438 database.
  The task created its own disposable container with tmpfs data, no host bind mount,
  and the existing locked PostgreSQL 16.15 image digest. Existing 55433/55434 databases
  were not used. The DSN validator rejects those ports, foreign databases/users,
  non-loopback names, URL options/passwords and ambient libpq overrides.
- Actual PG assertions cover source UUID ordering, terminal binding history, roots and
  parent isolation, SELF/Organization/explicit DENY, disabled-object inspection,
  unchanged policies/users/Outbox and all four directory record collections,
  equal connection backend PID inside authentication and directory SQL, and concurrent
  revoke blocking until read completion followed by denial of the next read.
- Actual middleware plus router tests cover 401/403, Service exclusion, Human parent,
  safe error buffering, field allowlists, query closure, sparse pages and no rejected
  metadata. They use a documented exact-route shim for the pending shared admission
  patch. This is **not** production `create_production_app` composition evidence.
- All four GETs prove no-store/no-cache on 200/401/403/422/503. Additional tests prove
  replacement of conflicting cache headers, preservation of unrelated responses,
  acceptance above the credential-only 16 KiB limit, and a no-store 413 at the unchanged
  ordinary 1 MiB request limit. Privacy does not reclassify a directory as a credential.
- Broader identity/organization/API/mount regression: **82 PASS / 4 SKIP**. The skips
  were one existing mount PG test and the three directory PG tests when the separate
  DB variable was absent; those three passed in the dedicated run above.
- Wrong-environment grants are denied before reading a source window. Two independent
  source reviews found no blocking defects; additional record immutability and disabled
  history assertions recommended in review were implemented and passed.
- Ruff, strict mypy and baseline validation PASS. Mypy checked all nine owned Python files.
  No assertions or existing
  tests were weakened. No new dependency was installed.

Dedicated test command (with the repository's existing Python 3.12.7 environment and
the validated task-only synthetic DSN):

```sh
PYTHONPATH=apps/api SECURITY_DIRECTORY_TEST_DATABASE_URL="$DIRECTORY_TEST_DSN" \
python -m pytest apps/api/tests/test_security_directory_service.py \
apps/api/tests/test_security_directory_http.py \
apps/api/tests/test_security_directory_postgres.py -o addopts='' -q
```

Final result: `69 passed in 12.21s`. The owned disposable container was stopped after
this final run, as requested by the integration owner. No existing container or database
was stopped, removed or changed; no real or shared database is part of this handoff.

## Remaining boundaries and next ready

The integration owner must apply/review the shared composition changes, update
the shared contract and run actual production composition plus frontend/browser gates.
Human visual acceptance and real identity/organization integration are pending; synthetic
evidence does not satisfy V1 acceptance. Rollback removes the router/state/admission
changes and UI entry wiring, leaving domain data and permission history unchanged.

User profile names/username/phone/email have no durable PlatformUser schema or write
contract. Organization/Unit name/code updates, membership revoke/primary changes,
Unit-member directory, user/organization imports and provider lifecycle APIs are also
not implemented by these reads. They require separately recorded exact contracts and
state/version/source rules. Existing Human bind/unbind and provider registration remain
commands with independent authorization; no real identity binding, expansion or account
security mutation was performed. Existing user/org lifecycle DTOs have no optimistic
version field; the transaction latch is not stale-draft conflict detection.
