# Phase 4 / S1-03 — Role Catalog & User Role Assignment

## Task and start gate

- Requested baseline: `d50bf5cbf6bebfca199a5bb82ac60fffdc3ff48b`.
- Task branch: `codex/phase4-s1-03-role-catalog`; local only, no push.
- Scope: explicitly separate Platform Role and enterprise-global Business Role catalogs,
  active/disabled lifecycle, durable Platform User assignments, queries, HTTP contracts,
  PostgreSQL repositories, up/down migration and tests.
- No Casbin enforcement, permission evaluation/policy/data scope, new dependency, or change to
  the existing Identity / Organization core contracts.
- Protected at entry: `docs/PROJECT_STATUS.md`,
  `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`,
  `docs/tasks/PHASE3-SPIKE3-keycloak-platform-user-casbin.md`, and every existing untracked path
  under `spikes/`. None is edited or staged.
- Staging area was empty at entry. All implementation remains unchanged.

Read sources: `AGENTS.md`, canonical baseline README, Product, Domain Model, Architecture,
Execution Protocol, Frozen UI Rules, Technology Stack, Dependency Baseline and V1 DoD;
`CONTEXT.md`, `docs/PROJECT_STATUS.md`, ADR index and ADRs 0003/0004/0005; S1-01/S1-02 task
records, current F9 handoff, existing identity/organization domain, application, API, PostgreSQL
adapter and regression/migration tests, and CI configuration.

Authority remains P0 Frozen Baseline/ADR > P1 formal Figma > P2 contracts/schemas > P3 code >
P4 fixtures > P5 assumptions. The new task supersedes the earlier frontend prohibition on starting
S1-03; it does not authorize S1-04/S1-05 or a change to P0.

## Confirmed test seams

The user confirmed these boundaries on 2026-09-22:

1. Public Role Service / Repository behavior.
2. HTTP API contract.
3. Migration up/down interface and PostgreSQL integration.
4. Existing S1-01, S1-02 and frontend regressions run unchanged.

Implementation resumes using these confirmed seams after the approval recorded below.

## CONFLICT REPORT — CR-S1-03-001

Status: resolved by user approval of option A on 2026-09-22 (reply: “同意”).
The report below retains the original evidence and alternatives; only option A is authorized.

### Exact evidence

1. `docs/baseline/ARCHITECTURE_BASELINE.md:55-56` requires state-changing platform transactions
   to persist domain changes and a Transactional Outbox record in the same transaction, with
   asynchronous, idempotent, observable dispatch. This clause has no recorded S1 exception.
2. `apps/api/agent_platform_api/persistence/identity_repository.py:49-59` commits Platform User
   creation with only its domain INSERT. The analogous Organization creation transaction is
   `apps/api/agent_platform_api/persistence/organization_repository.py:31-51`; membership
   creation starts at line 221. No Outbox write accompanies those transactions.
3. `migrations/platform/0001_identity.up.sql` and `0002_organization.up.sql` define the current
   identity and organization tables/triggers, but no Outbox. A case-insensitive search for
   `outbox|dispatch` in `apps/api`, `migrations` and `contracts` found no implementation.
4. The current request bounds delivery to role catalogs and Platform User role assignments,
   while preserving Identity / Organization core contracts. It does not explicitly forbid an
   Outbox, but it does not define a staged exception to P0 or authorize a wider dispatch rollout.
5. `docs/baseline/EXECUTION_PROTOCOL.md:47-62` requires reporting and stopping for a material
   unresolved conflict between P0 and existing behavior before choosing an interpretation.

This is a P0-versus-existing-persistence conflict affecting the implementation pattern for the
new role writes, not a conflict in the meaning of Platform Role or Business Role. Missing ordinary
role CRUD/query/migration code is not itself a blocker. Supporting only Platform User assignments
in this task also does not redefine the baseline's future Service Identity eligibility.

### Affected behavior and risk

Creating/disabling roles and assigning/revoking users are state-changing platform transactions.
Copying the existing S1 repository pattern would omit the frozen atomic Outbox obligation.
Implementing only event persistence and silently deferring dispatch would choose an unrecorded
interpretation of the same clause. Implementing shared delivery/retry/consumer semantics and
retrofitting S1-01/S1-02 would expand the current task without an explicit scope decision.

Without an agreed boundary, a successful domain commit could lack the durable notification needed
by future consumers. No authorization consumer, Casbin synchronization, business event vocabulary
or production dispatch destination is invented in this report.

### Options requiring user decision

**A — Recommended bounded amendment:** authorize a minimal role-owned transactional Outbox for
S1-03 role and assignment mutations, with atomicity/rollback tests through agreed public seams.
Explicitly defer dispatch/consumer integration and existing S1-01/S1-02 retrofit to a separately
tracked task. Record this staged exception in the owning architecture baseline; keep all other
role, identity, organization and permission boundaries unchanged. No new dependency or middleware.

**B — Separate prerequisite:** scope and approve the shared Outbox delivery foundation first,
including ownership, event/consumer contracts, retry/idempotency, observability and rollout; then
resume S1-03 against that accepted interface. Any existing-feature retrofit needs explicit scope.

**C — Explicit S1-03 exception:** approve domain-only role transactions at this stage and record
the temporary P0 exception plus the later Outbox migration/integration gate. This carries a larger
consistency gap than A and is not the recommendation.

Option A is being applied to the Architecture Baseline. No frozen domain meanings, ADR,
Identity / Organization core contract or permission semantics are changed.

### Approval scope and subsequent validation

Approval must identify the option, the Outbox/dispatch boundary, treatment of the pre-existing S1
gap, and any authorized P0 amendment. For A, the follow-up work would document the approved
exception, add only new role-owned persistence, verify role/assignment plus event atomicity and
rollback, preserve both existing schemas/facts, and run the complete requested regression gates.
Up/down tests would run only against the isolated disposable PostgreSQL test database; production
rollback or deletion is not authorized. No downstream consumer is deployed by S1-03.

## Execution plan after approval

1. Record the staged exception and separately tracked follow-up.
2. Test-first role creation, explicit Platform/Business separation, lifecycle and assignments.
3. Add static parameterized PostgreSQL persistence and atomic role-owned Outbox, up/down tests.
4. Add HTTP contracts and public-interface tests; keep existing identity/organization contracts.
5. Run baseline, backend, PostgreSQL and frontend regressions, then review explicit staged
   differences and create a local implementation checkpoint. No push or next-phase work.

## Implementation result — 2026-09-22

Status: PASS_WITH_LIMITATIONS. Role catalog and Human Platform User assignment acceptance is
implemented. CR-S1-03-001 is resolved by the approved staged exception; Outbox dispatch and the
existing S1 retrofit remain explicitly deferred, not claimed delivered.

### Domain and persistence

- Separate `PlatformRole`, `BusinessRole`, `PlatformRoleAssignment`, `BusinessRoleAssignment` types,
  concrete Services/Repositories, and PostgreSQL tables under `platform_role`.
- Shared record shapes and private persistence helpers avoid duplicated mechanics without unifying
  role aggregates, ownership, identity or permissions. Business Role has no Business owner ID.
- UUID identifiers; exact case-sensitive code uniqueness within each catalog; active/disabled role
  lifecycle. Metadata updates other than lifecycle are not exposed in this stage.
- Human-user-only assignments, concurrent active uniqueness, role/user eligibility locked in the
  transaction, terminal revoke with timestamp, new ID on reassignment, preserved histories.
- Strong V1 physical deletion policy: deny all ordinary role/assignment deletes, including unused
  roles. Restrictive foreign keys preserve existing Platform User subjects.
- `0003_role_catalog` up/down, no ORM/new dependency, static parameterized Psycopg 3 SQL. Role writes
  and minimal Outbox insert share a PostgreSQL transaction. No dispatcher or provider-private access.

### API and sources

`contracts/role-catalog.v1.md` documents 20 explicit HTTP operations and executable OpenAPI models.
Each catalog supports create/list/detail/lifecycle, restrictive delete, assign/revoke/history, and
per-user role/history queries. Target disabled users return 403; conflicts 409; unknown/cross-catalog
targets 404; invalid/extra input 422; missing configured service 503.

Queries are catalog/assignment facts, not effective permission decisions. No Business AI creation
path, frontend integration, permission policy/data scope, Casbin, DSH or Flowable work is introduced.
`CONTEXT.md` and frozen Domain Model already contain the correct meanings and remain unchanged.

### Validation

- Backend Ruff and strict mypy: PASS (41 source files).
- Full Python suite including real PostgreSQL: 64 passed (25 existing + 39 S1-03).
- PostgreSQL coverage: 22 tests total, including all 4 existing S1-01/S1-02 regressions.
  New cases include up/down/up, existing user/unit/membership preservation, future-reference
  restrictive rollback, role/assignment lifecycle, duplicate concurrent writes, SQL input safety,
  HTTP PostgreSQL wiring, and Outbox failure rollback for all four mutation kinds in both catalogs.
- Frontend unchanged: lint/typecheck/test/build PASS; 52 files / 222 tests.
- Existing production browser anti-drift: 29 PASS; negative self-test: 1 PASS.
- Canonical baseline validator: PASS. Existing S0 validator: PASS_WITH_LIMITATIONS, same four gates.
- `uv lock --project apps/api --check --offline`: PASS; no manifests/locks/licenses changed or new
  package installed. CI already discovers S1 tests and now also runs the canonical baseline validator.

TDD used the previously confirmed public Service/Repository, HTTP and migration seams. The added
Outbox fault injection affects only the isolated external test database; observable assertions use
public role/history/event readback. No tests were deleted or weakened. Browser evidence remains
ignored under `.local/`, outside commits. No human visual or production integration claim is made.

### Limitations and next ready

- CR-S1-03-001 option A deliberately defers dispatch/consumer integration and old S1 Outbox retrofit;
  see `OUTBOX-follow-up.md`. Final V1 delivery/idempotency/recovery gates still apply.
- Authentication/authorization enforcement, Service Identity assignments and Business bindings are
  not part of this task. Administrative APIs are not ready for untrusted production exposure.
- Lists are unpaginated, diagnostic Outbox readback is not a consumer cursor, and per-command
  connections do not add pooling. Future requirements need their own scoped work.
- Frontend stays Mock/Hybrid; no new role API wiring or visual redesign. Existing build chunk sizes
  remain unchanged; this is not V1 acceptance or new human visual approval.
- Production rollback retains role/history/Outbox data; destructive down is only tested in the
  dedicated local tmpfs PostgreSQL database with synthetic data.
- Next ready: user review of S1-03 and an explicitly authorized subsequent task. Do not start
  S1-04/S1-05 or Outbox follow-up automatically. No remote push.

Files: role domain/service/repository/in-memory/API module; PostgreSQL adapter and migration runner;
main composition root; migration 0003 up/down; three role test files; role contract and README links;
approved architecture exception, baseline index, this task and Outbox follow-up; CI baseline check.
The protected Project Status, Phase 3 records and `spikes/**` are untouched and unstaged.

## Archived pre-approval handoff (superseded by implementation result above)

| Field | Result |
| --- | --- |
| TASK | Phase 4 / S1-03 — Role Catalog & User Role Assignment |
| STATUS | FAIL — conflict gate prevented implementation; not a failing role test |
| BRANCH | `codex/phase4-s1-03-role-catalog` |
| COMMIT | Report-only local checkpoint; exact SHA supplied in the handoff |
| DOMAIN MODEL | Frozen meanings read and preserved; no model changes |
| MIGRATIONS | None added or executed |
| API | None added or changed |
| ROLE RULES | Platform/Business separation and enterprise-global Business Role remain frozen |
| ASSIGNMENT RULES | Requested Platform User assignment rules recorded; not implemented |
| TEST RESULT | New role, PostgreSQL, S1 and frontend regression suites not run in this stopped task |
| BASELINE VALIDATION | `python tools/validate_baseline.py`: PASS on 2026-09-22 |
| FILES | Only this new task/conflict report |
| ARCHITECTURE DECISIONS | No new decision applied; CR-S1-03-001 awaits approval |
| LIMITATIONS | S1-03 functionality and acceptance remain unimplemented/unverified |
| NEXT READY | Resolve CR-S1-03-001, then resume S1-03 only |

Protected changes remain unstaged. No dependency installation, schema/data mutation, remote push
or work on S1-04/S1-05 occurred.
