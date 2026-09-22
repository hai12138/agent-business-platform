# Phase 4 / S1 — Access Control Closure

## Start gate — 2026-09-22

- Requested and verified base: `e2b52409a8dc726b875115ba050d7f62dc566be6`.
- New local branch: `codex/phase4-s1-access-control-closure`, created from that exact commit.
- Scope: S1-04 Authorization Decision Engine, S1-05 Permission Policy / Data Scope /
  Enforcement, necessary existing-frontend integration, and S1 Access Control Final Acceptance.
- No S2, Flowable, DSH, Knowledge/Model/Release Runtime, Figma redesign, new unapproved
  dependency, destructive production operation, remote push or PR.
- Protected at entry: `docs/PROJECT_STATUS.md`, both untracked Phase 3 task records
  (`PHASE3-SPIKE2-dsh-runtime-adapter.md`, `PHASE3-SPIKE3-keycloak-platform-user-casbin.md`),
  and all existing untracked `spikes/**` files. Read-only inspection is allowed; editing,
  staging and cleaning are not. SHA-256 snapshots cover all 32 protected files.
- The staging area was empty. Only this new task/report is owned by the current checkpoint.

Sources read: `AGENTS.md`; every canonical baseline file and ADR index; ADRs 0003–0006;
`CONTEXT.md`; protected Project Status; S1-01/02/03 task records; contracts README and Role
Catalog v1; relevant Identity/Organization/Role public interfaces; Keycloak/Casbin Spike
boundary, results and Phase 3 record; dependency manifests/locks/license records; F9 frozen
rules and O10/O14/O05 mapping/audit evidence; frontend session, HTTP and role-management seams.
Three parallel read-only audits checked security semantics, dependency consumability and
frontend compatibility. No audit changed files or called production services.

Authority: P0 Frozen Baseline/ADR > P1 formal Figma > P2 contracts/schemas > P3 production code
> P4 Mock/tests > P5 assumptions. Existing Spike and Mock examples cannot fill a missing P0
security decision by themselves.

## Approval and active execution — 2026-09-22

The user explicitly approved **A (A1+A2)**: “批准 A（A1+A2）”. CR-S1-AC-001 is resolved
within that scope. CP1–CP6 resume on the same branch; the former report-only FAIL below is
archived evidence, not the current implementation result. No additional production operation,
real bootstrap, new dependency or S2 work is authorized. Public Service/Repository, HTTP,
migration/PostgreSQL and frontend-visible seams in the approved plan are the test boundaries.

### Active checkpoints

- CP1: `308ca8e` — approved scope/admin baseline, terminology, typed-contract specification,
  approved exact Casbin/SimpleEval lock and license/hash evidence. Baseline/lock checks PASS.
- CP2: `de5f4d1` — provider-neutral authentication and typed replaceable authorization engine;
  83 authentication + 71 decision tests PASS. No credentials persisted or real IdP changed.
- CP3/CP4: `aef3127` — migration, atomic policy/Outbox/current-fact enforcement, bounded bootstrap and
  common HTTP boundary implemented; complete backend regression is 440 PASS, including
  unchanged S1-01/02/03, PostgreSQL, migration and disposable-target safety tests.
- CP5: `6cd8550` — existing frontend API/PKCE/role integration passes 240 tests and Mock browser guards;
  real API browser acceptance is 7/7 PASS with a synthetic external IdP. No Figma redesign,
  real Keycloak browser acceptance or full Audit Center claim.
- CP6: completed with **PASS_WITH_LIMITATIONS**, as detailed below. All 32 protected-path hashes
  remained identical. No old backend regression test has been changed; CI now starts the isolated DB
  before the complete suite, preserving the mandatory PostgreSQL gate instead of skipping it.

Security review found an internal trust mismatch: counting an enabled binding to any registered
provider could leave a last administrator outside the production verifier's single trusted issuer.
The implementation now durably pins initialization's trusted issuer/environment, checks runtime
agreement and counts only matching provider bindings. Public negative/concurrent PostgreSQL tests
PASS. This implements A2's trusted-provider condition; it is not a new IdP trust or recovery rule.

## Final acceptance and handoff — 2026-09-22

**TASK:** Phase 4 / S1 — Access Control Closure (S1-04, S1-05, necessary frontend integration).
**STATUS:** PASS_WITH_LIMITATIONS. All ten scoped acceptance scenarios pass; external production
deployment, full Audit Center and Business/Workflow Runtime are not included in that claim.
**BRANCH:** `codex/phase4-s1-access-control-closure`. No push or PR.

### Commits and checkpoints

| Checkpoint | Local commit | Evidence |
| --- | --- | --- |
| Decision report | `d5f0ff3` | Archived security gap report; subsequently resolved by A1+A2 approval. |
| CP1 | `308ca8e` | Approved scope/admin rules, glossary/contracts, exact dependency/license/hash records. |
| CP2 | `de5f4d1` | Verified provider-neutral identity and replaceable typed Casbin engine; 154 focused tests. |
| CP3/CP4 | `aef3127` | Platform-owned migration, policy/current facts, atomic enforcement/bootstrap/guard; 440 final backend tests. |
| CP5 | `6cd8550` | Real session/role frontend and browser harness; 240 frontend tests and 7 real-API browser checks. |
| CP6 | This final evidence checkpoint | Full acceptance, independent review, limitations and protected-file verification. |

### Architecture, rules and contracts

- **S1 ARCHITECTURE / AUTHORIZATION ENGINE:** verified authentication resolves a typed stable
  principal; Application loads current facts, calls AuthorizationService -> Engine Port ->
  Casbin Adapter, and enforces the result before commit/response. Only the adapter imports
  Casbin. Default DENY, explicit DENY override, exact catalog and safe decision metadata.
- **SUBJECT MODEL / SERVICE IDENTITY:** Human Platform User and Service Identity retain
  separate stable IDs, external bindings and role assignments. Issuer/sub is not a platform
  primary key. Service cannot gain Human membership, Platform authority or Human Task actor
  status. Unbind/revoke is terminal history; subsequent reassignment creates a new record.
- **PERMISSION POLICY:** Platform and Business catalogs remain separate. Business policy is
  explicitly bound to Business and version; the global Business Role is not owned by a Business.
  Unknown/cross-catalog parents and forged child selectors fail before mutation. No default
  policy, wildcard, provider role or preview flag grants authority.
- **DATA SCOPE / ORGANIZATION INTEGRATION:** all six approved A1 scopes are enforced from
  authoritative PostgreSQL ownership, enabled organization/path and effective memberships.
  Direct-unit differs from subtree; primary is not a privilege; selected context only narrows.
  Unknown required facts deny. A known-disabled Control Plane inspection/lifecycle exception
  never restores Business access. No Keycloak Group is a platform organization SoT.
- **ENFORCEMENT:** production `/v1` APIs fail closed, including mounted/root-path deployments.
  Commands and scoped lists/details use Application enforcement, not router-authored policy
  expressions or UI visibility. Body actor/role/owner claims are not accepted. HTTP success
  is buffered until transaction commit. Real 401/403 never becomes Mock success.
- **POLICY VERSION / ARCHITECTURE DECISIONS:** PostgreSQL version and principal facts are read
  on each request. Only same-version policy material may be cached; decisions are not cached.
  Two independently warm Applications observe remote replacement/revocation. V1 uses one
  database security latch across platform operations for atomic ordering; this is deliberately
  serialized and not a throughput claim. No new infrastructure middleware or connection pool was introduced.
- **A2:** explicit one-time local bootstrap nominates an existing enabled bound Human; no
  network bootstrap, first-login promotion or permanent bypass. Durable trusted issuer/env
  must match the verifier. Deferred database guards preserve at least one effective bounded
  administrator, including concurrent disable/revoke/policy/provider/binding changes.
- **FRONTEND INTEGRATION:** existing login/role layouts, shared components and default complete
  Mock/Hybrid preview are retained. Explicit API mode uses PKCE, memory-only bearer, minimal
  real User queries, role/lifecycle/assignments and a finite Platform policy matrix. Narrower
  or non-default-environment policies remain read-only in that simplified editor. Backend
  gaps remain explicit in `docs/frontend/BACKEND_CONTRACT_GAPS.md`.
- **MIGRATIONS:** `0004_access_control.up.sql` / `.down.sql` add `platform_access` state,
  immutable policy revisions, decision audit, Outbox, machine bindings/assignments and guards.
  Old migrations are unchanged. Up/down/up preserves existing Identity/Organization/Role
  facts. Future references refuse down atomically. Destructive down is disposable-test-only;
  production rollback retains history and either retains enforcement or stops protected access.
- **API / CONTRACTS:** additive session/catalog/decision and versioned role-policy GET/PUT;
  minimal User list/detail; six explicit machine binding/Business Role assignment endpoints.
  Existing S1 DTOs are preserved. OpenAPI marks production `/v1` with Bearer security.
  See `contracts/access-control.v1.md` and the API authorization configuration guide.
- **AUDIT EVIDENCE:** subject ID/type, action/resource ID/type, effect/code, policy version,
  trace and time are durable. Failed commands roll back success records and retain a denial;
  admitted empty queries record the filtered-query receipt. Policy/bootstrap/machine events
  and their facts share a transaction. No complete Audit Center or dispatcher is claimed.

### S1 Final Acceptance — ten scenarios

All test paths below are under `apps/api/tests/`; browser evidence uses public UI/HTTP seams.

| Scenario | Result | Evidence |
| --- | --- | --- |
| 1. Authorized user allowed | PASS | `test_access_http.py`, actual unit creation in `test_access_final_acceptance.py`, browser-created role read back from PostgreSQL. |
| 2. Unauthorized user denied | PASS | Unassigned Human command denial/audit, real HTTP 403 and read-only browser. |
| 3. Revoke affects next request | PASS | Current revocation tests and warm Applications; already-open browser form refuses next submit after real revoke. |
| 4. Disabled user denied | PASS | Current resolver/HTTP tests; no active subject or usable request after disable. |
| 5. Organization/membership fail closed | PASS | Disabled organization/path, inactive/expired/future membership and multi-membership scope tests. Historical facts retained. |
| 6. Platform Role does not leak to Business | PASS | `test_authorization_decision.py` plus real assignment facts in `test_access_final_acceptance.py`; no Business grant inferred. |
| 7. Business Role does not grant Control Plane | PASS | Real Platform command rejected for Business-only role. |
| 8. Service cannot replace Human | PASS | Typed task primitive, separate machine persistence/API negatives, browser Human-login rejection. |
| 9. UI/backend agree | PASS | Allowed/read-only/revoked browser states and corresponding public API decisions; authority always rechecked. |
| 10. Direct API cannot bypass | PASS | Authenticated unauthorized HTTP commands, unknown routes, forged selectors, cross-catalog policy parents and mounted-prefix negatives. |

### Test result and baseline validation

- `python -m pytest apps/api/tests tests -ra` with the dedicated S1 PostgreSQL target:
  **440 passed in 80.49 seconds**, no skips/failures. Includes unchanged S1-01/02/03 tests,
  migration/rollback, PostgreSQL, concurrency, current facts, HTTP and 23 pure target-safety tests.
- `ruff check apps/api tests tools`: PASS. `mypy apps/api/agent_platform_api apps/api/tests`:
  PASS, 86 source files. Browser Node syntax and Python harness static checks: PASS.
- `pnpm run ci`: lint/typecheck/test/build PASS; **57 files / 240 tests**. Existing chunk-size
  warning only: main 890.47 kB, BPMN 575.08 kB, before compression.
- Real API browser: **7/7 PASS**, 4 standard one-use PKCE exchanges, 82 verifier introspections,
  no page errors, five screenshots visually inspected. Ignored evidence:
  `.local/access-control-browser/2026-09-22T10-03-24-074Z/report.json`.
- Existing Mock anti-drift: **29 PASS**, negative self-test **1 PASS**; ignored evidence under
  `.local/frontend-f9-antidrift/` at 2026-09-22 09:00–09:01 UTC. No human visual sign-off implied.
- `tools/validate_baseline.py`: PASS. `uv lock --project apps/api --check --offline`: PASS,
  31 packages. Compose configuration: PASS. `tools/validate_s0.py`: PASS_WITH_LIMITATIONS,
  its four pre-existing mirror/candidate/DSH/Flowable gates remain unchanged and unwaived.
- Actual Casbin 1.43.0 and SimpleEval 1.0.8 wheel hashes rechecked against manifest/lock;
  no ORM, SQLAlchemy, Alembic, psycopg_pool or other unapproved dependency added.
- Staged names/full changes reviewed before each local commit. All 32 protected files remain
  SHA-256 identical; no `.local`, external checkout, temporary artifact or real secret committed.
  Browser/helper processes exited; only this task's disposable PostgreSQL service was stopped.
  Its synthetic tmpfs data is disposable and reproducible; no real environment was modified.

### Security findings, limitations and deferred items

Closed during implementation/review: trusted-issuer mismatch in last-admin counting; mounted
path enforcement bypass; destructive test-target URL/ambient-parameter overrides; empty-query
audit and all-DENY behavior; write-only/self-read-removal policy receipt behavior; machine-route
delegation wiring; missing cross-catalog parent evidence; role-page first-render null access.
Public regressions preserve these fixes. Final independent review found no remaining reproducible
blocking finding; it is not a claim of comprehensive penetration testing.

LIMITATIONS: external IdP browser acceptance used a synthetic provider, not a customer Keycloak
realm. No real credentials/bootstrap, production migration, load test, disaster recovery test,
multi-host load deployment, human visual approval or remote CI run was performed. Database
latch throughput requires a separately scoped performance gate. Simplified policy UI intentionally
does not edit arbitrary scoped/Business policies; missing profile/provider/organization queries
remain registered gaps. Production realm/client/TLS/secret provisioning remains operator work.

DEFERRED ITEMS: authoritative future Business/Task resource adapters, Flowable/DSH integrations,
Outbox dispatcher and separately scoped old-S1 event retrofit, full Audit Center and remaining V1
dependency/runtime gates. None is implemented or silently waived; unknown runtime facts deny.

FILES: authentication/authorization domain, Application and adapters; platform persistence and
migration 0004; new public API/PG/engine/browser tests; frontend Access/PKCE/Role services and views;
contracts/configuration/task/integration/gap docs; approved baseline/glossary and dependency records;
CI database ordering. Use the named local commits for the complete exact path inventory.

CONFLICTS: CR-S1-AC-001 resolved by explicit A1+A2 approval. No remaining frozen-architecture
conflict or new unapproved dependency. Protected Project Status/Phase 3/spikes are untouched.
NEXT READY: S1 scoped access-control closure is ready for user review and a separately authorized
next phase/deployment task. Stop here; do not automatically begin S2.

## Archived pre-approval result

Status: **FAIL — security-decision gate, not a failed implementation test.**

The start audit is complete. S1-04/S1-05 implementation and S1 Final Acceptance have not begun.
Two material authorization choices have no defined answer in the canonical sources. The
requested stop condition 6 applies. This report proposes a bounded decision; it does not adopt
it or change any frozen rule. There is no demonstrated incompatible S1-01/02/03 contract or
need for a new architecture dependency.

## CONFLICT REPORT — CR-S1-AC-001

State: **APPROVED — A1+A2**, 2026-09-22. Owner: product/security decision owner (user).
The following evidence and alternatives preserve the pre-approval report. Option B was not selected.

This is a security-specification gap, not a claim that ordinary missing authorization code,
SQL, migrations, tests or API wiring conflict with the architecture.

### Evidence and effect

1. `docs/baseline/DOMAIN_MODEL.md:45-47` defines Business Permission Policy as Business-scoped
   and relating roles, resources, actions, data scope and current facts. It does not enumerate
   Data Scope or specify organization membership expansion.
2. `docs/baseline/ARCHITECTURE_BASELINE.md:82-87` requires current authorization, separation
   of data scope/task relationships/business rules, unknown-state denial and next-request
   revocation. `docs/adr/0004-authorization.md:7` preserves the same boundaries. Neither defines
   organization-wide versus unit-only access, multiple membership selection or disabled
   intermediate-node traversal.
3. The current Epic explicitly requires formal Data Scope whose concrete enum and semantics
   come from the Canonical Baseline. Its examples are not a complete truth table.
4. `spikes/identity-access-keycloak-casbin/docs/BOUNDARY.md:56-62` proves matching-allow plus
   no-matching-deny and gives contextual scope examples. `src/access_model.py:122-134` only
   demonstrates tenant, single unit and owner matching. `docs/RESULTS.md:81` requires
   authoritative relationship facts; `:103` forbids directly promoting the Spike code.
   Its tenant example cannot override independent-customer V1 deployment in
   `docs/baseline/PRODUCT_BASELINE.md:91-92`.
5. Formal Figma O10 requires last-administrator protection: recorded live-source evidence in
   `docs/frontend/F9-CONFORMANCE-AUDIT.md:2684-2704`, especially `:2695`. O14 requires no
   default high-risk grants (`:2717`). These UI requirements do not define which real
   permissions make a principal an administrator or who can issue the first grant.
6. `apps/web/src/data/control-plane.ts:4-14` expressly limits `role.manage` to synthetic
   preview data. `apps/web/src/data/security-config.ts:15` and `:37` use a preview
   `last_administrator` flag. Those fields cannot be trusted or promoted to production root
   authority. `contracts/role-catalog.v1.md:15-19` deliberately leaves the prior APIs behind
   the future authentication/authorization boundary, without inventing actor-grant semantics.

For example, a user belonging only to a purchasing unit could receive access to either that
unit or every unit in the company if the implementation silently chooses a meaning for
`organization`. Similarly, promoting a role name or Mock flag to administrator could create
a privilege-escalation path; enforcing default deny without an authorized initial grant path
could leave the installation permanently locked out. These are substantive access decisions,
not naming or storage choices.

### Option A — recommended bounded clarification

Both A1 and A2 below are approved explicit security rules. Record them in the owning canonical
Domain/Architecture/Security baseline sections and versioned authorization contract before
implementation. They were proposals in the original report and are now approved by the user.

#### A1. Explicit V1 Data Scope semantics

Every scope is subordinate to the policy's exact platform/business domain, action/resource
type, environment and, for Business Permission, Business and Business Version. No scope is
a superuser grant; Organization membership alone grants no action.

| Proposed scope | Exact proposed meaning |
| --- | --- |
| `all` | All matching resources inside those policy boundaries only; never all Businesses or both role domains implicitly. |
| `organization` | Resource belongs to an Organization in which the Human subject has at least one currently effective membership in an enabled Unit with an enabled ancestor path. This deliberately means the whole Organization, not just that Unit. |
| `organization_unit` | Resource belongs to one of the subject's currently effective direct membership Units. No descendant expansion. |
| `organization_subtree` | Resource belongs to a direct membership Unit or its descendants in the same Organization; includes the anchor, and every node on the relevant hierarchy path must be enabled. A disabled/archived intermediate node cuts off traversal. |
| `self_owned` | Authoritative resource owner has the same stable ID **and principal type** as the current subject. It does not imply applicant, assignee or approval permission. |
| `explicit_resources` | An explicit set of platform resource IDs of the declared resource type, within the same policy boundaries. These IDs are not external IDs or implicit Unit IDs. |

- Human membership is effective only when active, within `[effective_from, effective_to)`
  (open-ended when no end exists), and all required Organization/Unit lifecycle facts are
  enabled. Use all effective memberships; `is_primary` is a preference, never a privilege
  selector. A requested organization context may narrow this set but cannot expand it.
- Service Identity has no inferred Human membership. It may use explicitly granted `all`,
  `self_owned` or `explicit_resources`; membership-based scopes fail closed for Service
  until a separately approved machine-organization relationship exists.
- Each resource decision requires at least one matching allow and no matching explicit deny.
  Multiple allow scopes therefore union; matching deny subtracts. Required but unavailable or
  unknown identity, lifecycle, hierarchy, ownership or policy facts deny the decision.
- When Organization/Unit relationships are used as data-access or scope conditions, their
  disabled/archived state cannot be bypassed with an `all` or explicit-resource policy.
  Independently and explicitly granted Control Plane inspection/lifecycle administration may
  inspect or re-enable a disabled target; that does not restore its Business access, bypass
  a disabled actor or override an explicit DENY. Policies/resources with no applicable
  organization relationship remain independent; do not fabricate an organization requirement.
- Scope applies server-side to queries and commands, not only returned UI hints. Root/leaf,
  cross-organization, multi-membership, effective-period, disabled-ancestor and list/detail
  equivalence cases become contract tests.

#### A2. Initial grant and last-administrator protection

- The customer installation operator explicitly nominates an existing enabled Human Platform
  User with an active binding to an enabled trusted Identity Provider. No automatic first
  login, Keycloak role, email, username or frontend flag becomes administrator.
- A one-time, operator-only local bootstrap command initializes a narrowly enumerated
  access-control administrator Platform Role, its policy and that user's assignment,
  transactionally with durable audit/Outbox evidence. It has no network bootstrap endpoint,
  reusable bypass token, hard-coded person or permanent bypass of AuthorizationService.
- The initial role covers Identity, Service Identity binding, Organization, Role/Assignment
  and Permission Policy administration only. The contract must enumerate exact actions;
  no wildcard future-action grant, Business action, Human Task approval, publication or audit
  export is implied. Ordinary new roles continue to have no permissions by default.
- Bootstrap requires an uninitialized access-control state; it must reject pre-existing
  formal policy state and reserved-role collisions without overwriting them. Concurrent or
  repeated bootstrap cannot grant additional users. Completed initialization is durable;
  later loss of all access never silently reopens bootstrap.
- A recoverable access-control administrator is an enabled Human with a current usable
  platform identity binding and effective, installation-wide permission for the complete
  bounded access-administration action set. No expiring membership or organization-scoped
  grant is used as the sole recovery path. Count effective authority, not names/flags.
- Any platform mutation that would remove the last such administrator must fail atomically:
  user/provider/binding changes, role disable/revoke and policy changes are included. Use a
  consistent transactional guard so concurrent removals cannot each observe another admin.
  Unknown required state fails closed. Keep at least one such administrator, without making
  their actions exempt from explicit DENY, audit or current-state checks.
- This guard concerns platform-controlled facts; it cannot promise an external IdP stays
  reachable or an external account stays enabled. Emergency recovery after external loss
  remains a separately authorized operator procedure, not a hidden API/bypass in this Epic.
  No real user nomination, credential creation or production bootstrap is authorized by
  approving the implementation specification; synthetic tests cover the mechanism.

### Alternative B

The owner supplies a different explicit Data Scope table and administrator initialization /
preservation definition. For example, use an explicitly selected organization context instead
of all effective memberships, or Unit-only permissions instead of whole-Organization scope.
Record that decision first and implement it with the same isolation and negative-test gates.

Continuing with Mock-only authorization or silently selecting a rule is not an acceptable
alternative: neither meets the requested S1 Final Acceptance.

### Impact, compatibility and rollback

- Product/security: A adds exact access boundaries and a trusted initialization authority;
  it does not change role ownership, Business semantics or create S2 resources.
- Domain: add formal Data Scope/admin guard terms only after approval. Preserve Platform
  User, Service Identity, Organization, Role and existing stable IDs/history.
- Contracts/UI: add typed policy/context/decision/session contracts and exact action mapping;
  protect existing APIs without replacing their DTOs or fabricating unsupported mutations.
  Preserve formal Figma layouts. Mock grants never authenticate real API calls.
- Persistence: new platform-owned authorization/policy/version/audit/bootstrap objects;
  machine bindings/assignments remain separately typed from Human facts. Do not rewrite old
  migrations or erase S1 histories. Policy writes and their events share one transaction.
- Dependencies: Casbin is already approved. No new technology choice or unapproved production
  package is authorized by A. Do not install a new JWT/crypto dependency silently.
- Rollout: implementation and validation use synthetic, isolated local environments first.
  Default deny without valid security configuration; no production bootstrap in this task.
- Rollback: retain policy/assignment/audit history, stop protected writes and restore a
  compatible **still-enforcing** application. Never expose the pre-enforcement API publicly
  as a rollback shortcut. Destructive down is only for the dedicated disposable test DB;
  restrictive future references block and roll back down atomically.

## Ordinary implementation gaps — not stop conditions

- PyCasbin `1.43.0` is hard frozen in the manifest and accepted ADR 0004. The existing actual
  wheel hashes match the frozen records: Casbin
  `63a3d1228870250e859ccd94133fe478821093f71dd37f05e0baa0c6fea26623`; its previously verified
  SimpleEval `1.0.8` transitive wheel
  `c9c4ff42879ebf0c05f6562cb81031869948916be343bcc950b81fcc081fe9ce`.
  Adding these exact artifacts to the formal lock/license inventory is implementation work,
  not a new Casbin selection. Nothing was installed in this checkpoint.
- Existing `iss/sub` resolution maps asserted claims; it is not token verification.
  AuthenticationVerifier must precede it. Select a supported Keycloak interface, check its
  official contract before implementation, and reject missing/invalid verification rather
  than trust caller IDs or the Spike's base64 decode. No dependency is inevitably required
  beyond the approved stack merely because a verifier has not yet been written.
- Additive, explicitly administered external Service Identity bindings and machine role
  assignments can preserve the Human-only S1 contracts. Never infer a machine from a name,
  client ID convention or a Human binding; never permit it as Human Task actor.
- Self-approval/task primitives consume authoritative typed constraints and relationships;
  no Flowable state machine or procurement-specific action is needed. Do not generalize
  example owner/assignee checks into unconditional authority.
- Frontend role DTO/status/assignment adaptation, supported list/detail calls and real
  decision readback are ordinary work. Unsupported metadata editing or unrelated modules
  keep their approved Mock/Hybrid boundary; a real 401/403 never falls back to Mock success.

## Implementation and checkpoint plan after the decision

1. **CP1 — approved semantics and public contracts.** Record the decision in canonical
   sources, typed Subject/AuthorizationContext/Decision/DataScope/HumanTask contracts and
   the finite action catalog. Test through public Service/Repository/API/migration seams,
   not private method structure. The Epic authorizes these tests; no routine seam approval
   question is needed.
2. **CP2 — authentication and replaceable engine.** TDD one vertical decision slice at a time;
   stable Human/Service resolution, default deny, adapter-only Casbin, explicit deny override,
   unknown actions/resources and role-domain isolation. Pin approved artifacts in uv.lock;
   preserve dependency consistency and update license/hash evidence.
3. **CP3 — authoritative policy persistence.** New isolated platform authorization migration
   (next available sequence), immutable policy revisions/current version, separately typed
   Service bindings/assignments where needed, audit and atomic Outbox. Verify up/down/up,
   future-reference refusal and preservation of Identity/Organization/Role facts through
   public repositories against disposable PostgreSQL. No production down.
4. **CP4 — scope, revocation and enforcement.** Resolve current subject/role/membership/resource
   facts server-side; no client-supplied fact trust. Enforce real existing API commands and
   reads at a common Application boundary. Verify policy version each request; process-local
   caches cannot conceal revocation. Test two independently loaded instances against the
   same PostgreSQL authority, including warm cache then remote mutation. Bootstrap/last-admin
   transactions must have negative and concurrent tests.
5. **CP5 — existing frontend integration.** Add trusted session/decision and role/assignment
   adapters through Contract/Repository/Service. Keep layout and unsupported product preview
   intact. Test public frontend seams, expired/denied sessions, no fallback, and browser-visible
   allowed/denied controls plus direct HTTP attempts under the same authenticated subject.
6. **CP6 — S1 Final Acceptance.** Run the complete chain with allowed and unauthorized Humans,
   revoked role, disabled user, disabled Organization/Unit, inactive/expired membership,
   Platform/Business isolation, Service/Human isolation, frontend/backend agreement and direct
   API bypass rejection. Confirm decision/audit metadata and safe public reasons. Run unchanged
   S1-01/02/03 regression suites, Ruff/mypy/locked dependency check, baseline validator and
   frontend lint/typecheck/test/build; focused browser and existing anti-drift checks.

Each important checkpoint runs its focused tests and lint, explicitly stages owned paths,
reviews staged names and full diff, and creates a local commit. Final acceptance is a separate
evidence gate after code completion. Preserve protected file hashes at every checkpoint.
Keep generated screenshots/logs and downloaded artifacts ignored, not committed.

## Archived handoff (pre-approval, superseded)

| Required field | Current evidence |
| --- | --- |
| TASK | Phase 4 / S1 — Access Control Closure |
| STATUS | FAIL — CR-S1-AC-001 awaits a security decision; no acceptance claim |
| BRANCH | `codex/phase4-s1-access-control-closure` |
| COMMITS | Report-only local checkpoint; exact SHA supplied in the conversation handoff |
| CHECKPOINTS | Start audit and decision report only; CP1–CP6 not started |
| S1 ARCHITECTURE | Existing frozen Control Plane/Runtime/adapter boundaries preserved |
| AUTHORIZATION ENGINE | Approved Casbin identified; no new implementation |
| SUBJECT MODEL | Existing Human/Service separation preserved; no new binding applied |
| PERMISSION POLICY | No formal policy created or activated |
| DATA SCOPE | A1 is proposed, not approved or implemented |
| ENFORCEMENT | No new protection claimed; current APIs remain unsuitable for untrusted exposure |
| SERVICE IDENTITY | Existing separate registry unchanged |
| ORGANIZATION INTEGRATION | Existing authoritative facts unchanged; proposed scope rule pending |
| FRONTEND INTEGRATION | Read-only compatibility audit; no UI or session changes |
| MIGRATIONS | None created or executed |
| API / CONTRACTS | Unchanged |
| AUDIT EVIDENCE | Repository source references and protected-file hashes; no runtime decision evidence |
| TEST RESULT | Runtime/lint/typecheck/PostgreSQL/frontend/browser suites not run for this report-only stop |
| S1 FINAL ACCEPTANCE | Not executed; blocked before implementation |
| BASELINE VALIDATION | PASS — `tools/validate_baseline.py`, 2026-09-22; whitespace check also PASS |
| SECURITY FINDINGS | Undefined scope expansion and administrator trust/retention; no new vulnerability exploit claimed |
| FILES | Only `docs/tasks/S1-access-control-closure.md` |
| ARCHITECTURE DECISIONS | None newly accepted; A remains a proposal |
| LIMITATIONS | S1-04/S1-05 and final acceptance are unimplemented/unverified |
| DEFERRED ITEMS | Existing Outbox dispatcher/old-S1 retrofit and V1 external gates remain; no waiver or S2 work |
| NEXT READY | User approves A1+A2 (option A) or supplies alternative B, then resume CP1–CP6 on this branch |

No frozen baseline, production code, contract, migration, manifest/lock or Figma source is
changed by this report. No dependency installation, database mutation, remote push or PR occurs.
