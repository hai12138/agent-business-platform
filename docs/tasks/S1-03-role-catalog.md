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

No new tests have been written while the conflict below remains unresolved.

## CONFLICT REPORT — CR-S1-03-001

Status: unresolved; implementation stopped before choosing a persistence interpretation.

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

No option has been applied. No baseline, ADR, domain model or existing contract has been changed.

### Approval scope and subsequent validation

Approval must identify the option, the Outbox/dispatch boundary, treatment of the pre-existing S1
gap, and any authorized P0 amendment. For A, the follow-up work would document the approved
exception, add only new role-owned persistence, verify role/assignment plus event atomicity and
rollback, preserve both existing schemas/facts, and run the complete requested regression gates.
Up/down tests would run only against the isolated disposable PostgreSQL test database; production
rollback or deletion is not authorized. No downstream consumer is deployed by S1-03.

## Current handoff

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
