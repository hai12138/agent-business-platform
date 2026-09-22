# S2 — Business Modeling Core

## TASK / STATUS

Phase 4 / S2 — Business Modeling Core. CR-S2-001 **A1+A2 approved** by the user on
2026-09-22. Final S2 verdict: **PASS_WITH_LIMITATIONS**. Implementation, scoped automated
acceptance and local checkpoints are complete. See [final acceptance](S2-business-modeling-acceptance.md)
for evidence boundaries, remaining external gates and the full handoff. S3 is not started.
The original stop/report below is retained as decision history; its pending language and
archived handoff are superseded by this approval.

## Approved execution record

- CP0: `96c75aa`, report-only start gate.
- CP1 completed: `47ba1cf`, approved baseline and scoped Designer action recorded; validator PASS.
- CP2 completed: `c62631a`, typed Business foundation, immutable snapshots and secured API;
  full backend checkpoint 458 tests PASS, ruff PASS, mypy 105 files PASS.
- CP3/CP4 completed: `1bdf8e8`, typed proposal sections, rejected lifecycle, no-op saves, exact resource
  resolution, negative readiness/security checks, field/UI and node metadata, stable workflow
  artifact revisions and immutable dependency guards. First expanded full regression: 483 PASS;
  complete checkpoint regression: **490 PASS**, ruff PASS, mypy **107 files PASS**;
  baseline validator PASS. One preceding run had 489 passes plus a Windows socket-connect
  setup error; the affected unchanged S1 test and then the full suite passed on rerun. No test
  assertion, production pool, OS setting or existing S1 fixture was changed to obtain a pass.
- CP5 completed: `e2f2c9a`, opt-in real Business API while other modules remain Mock/Hybrid; first visible
  browser create/propose/confirm/role/field/freeze flow PASS with authoritative platform resource
  evidence. Frontend first full regression: 254 tests plus lint/typecheck/build PASS.
  Updated frontend gate: 256 tests PASS, lint/typecheck/build PASS. Final evidence is recorded in
  [S2 acceptance](S2-business-modeling-acceptance.md).
- CP6 dynamic A/B/C: after Core checkpoint `1bdf8e8`, randomly selected C = 社区种子交换登记.
  A采购/B工单/C all pass the secured HTTP + PostgreSQL definition-to-Frozen flow. Only a generic
  parameterized acceptance fixture was added; Core/migrations/React business templates were not
  changed for C. External registry evidence remains explicitly synthetic, not live integration.
- CP6 completed in the enclosing acceptance commit: final full backend **493 PASS**, including
  unchanged S1 and PostgreSQL tests; ruff PASS; mypy **108 files PASS**. Frontend **256 PASS**
  with lint/typecheck/production build PASS. Real browser 5 checks PASS; existing F9 anti-drift
  29 checks PASS; business conformance/filter checks PASS. No new dependency or remote write.
- Backend slices implement typed definitions, revisions/proposals, explicit binding, readiness,
  immutable Frozen snapshots, PostgreSQL audit/Outbox/dependency edges and S1-secured API.
  Initial full backend regression: 452 PASS (including unchanged S1 tests). Subsequent focused S2
  matrix: 18 PASS, including concurrent stale writes, immutable storage, Outbox failure, rollback
  RESTRICT, untrusted proposal binding rejection and freeze idempotency. Full typecheck: 105 files
  PASS. These earlier checkpoint counts are superseded by final CP6 evidence above.
- CP1: apply the exact approved Frozen/Published semantics and bounded UI exception; no S1
  administrator grant expansion, runtime, new dependency or protected-path change.
- Public test seams: typed Blueprint/Modeling Service and Repository; secured HTTP API;
  migration up/down and immutable-storage enforcement; frontend Service/Repository and visible
  browser operations. No private collaborator assertions. The user-approved CR validation plan
  and original Epic authorize this matrix without further routine confirmation.
- Use red/green vertical slices. Existing S1 test files remain regression inputs, not rewritten
  to accommodate S2. Record actual results per checkpoint; old PASS is not new evidence.

## Branch, baseline and protected work

- Requested and verified base: `f37789ea839e9b4d4a41670f7e2d27e681c008be`.
- New local branch: `codex/phase4-s2-business-modeling-core`.
- Checkpoint CP0: this report only; its enclosing commit supplies the definitive hash.
- Protected dirty paths: `docs/PROJECT_STATUS.md`,
  `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`,
  `docs/tasks/PHASE3-SPIKE3-keycloak-platform-user-casbin.md`, and `spikes/**`.
  All 32 non-ignored protected files were SHA-256 recorded before this report; no protected
  content is staged or changed by S2. The index was empty at the start gate.
- At CP0 there was no database operation. Later S2 validation used the guarded disposable
  PostgreSQL test database only. No push, PR, dependency installation or runtime integration.

## Scope and source audit

The requested Epic covers a generic Business aggregate, one active draft, revision history,
typed Blueprint and proposals, explicit human confirmation, resource resolution, generated
Knowledge Requirements, existing enterprise-global role binding, capability requirements,
BPMN artifacts, rules, independent Business Status, dynamic Data/UI Schema, source authority,
classification, deterministic readiness, dependency relations and immutable versions. It also
requires S1 authorization, transactional audit/Outbox, real Business frontend integration,
PostgreSQL rollback tests and three dynamic acceptance businesses. Procurement and tickets
remain fixtures, never product modules or templates.

Read authority: root `AGENTS.md`; `docs/baseline/README.md` and the ten canonical baseline
documents; `CONTEXT.md`; protected Project Status; accepted ADRs 0001–0007; S1 task records;
relevant F9 frozen rules, acceptance evidence and Business board mappings; contract index and
Business Capability schema; current Business/publication services and access action catalog.
Live Figma Design Context and screenshot were inspected for B12 (`147:996`) on 2026-09-22.
This is a targeted start-gate audit, not a complete S2 contract or visual acceptance claim.

Authority remains P0 baseline/ADR > P1 formal Figma > P2 contracts/schema > P3 code >
P4 fixtures > P5 assumptions. Source disagreement is handled by the Execution Protocol,
not by treating the current Mock implementation as product authority.

## CONFLICT REPORT — CR-S2-001

### Decision needed: pre-test freezing versus publication

The S2 request explicitly requires `Readiness -> pre-test freeze -> Immutable Business Version`,
describes `Published / Frozen Version`, and defers formal Business Capability publication to a
later Version/Runtime stage. This introduces a non-published version state that the current
canonical definition does not distinguish. Whether freezing grants publication status is a
cross-module decision: Testing, Business publication, Agent capability assembly and future
Runtime consumption must agree.

Exact conflicting sources:

| Source | Current rule / requested outcome |
| --- | --- |
| S2 request, stage objective and sections 1, 8, 17–19 | Freeze before testing; produce immutable Business Version; do not formally publish/execute Business Capability in S2; complete the real frontend flow without redesigning frozen UI. |
| `docs/baseline/DOMAIN_MODEL.md:65–69` | Business Definition has draft revisions and immutable versions after publication. |
| `docs/baseline/DOMAIN_MODEL.md:144–147` | Business Version is an immutable **publication snapshot**, with dependencies for interpretation/execution. |
| `CONTEXT.md:69–70` | Business Version is an immutable **published snapshot**. |
| [Live Figma B12](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-996), child `147:1003` | Publishing creates immutable Business Version and an assemblable Published Business Capability. B12 also blocks publication until mandatory dependencies pass. |
| `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md:58–60` | B12/B15 are publication check/result; B18 is version comparison. The publication result includes explicitly declared capabilities with immutable provenance. |
| `docs/baseline/FROZEN_UI_RULES.md:83–87` | A primary action needs a formal board/spec or P0 rule; a generic editor is not authority for new publish/create controls. |

The immutable-content rule itself is compatible and must remain unchanged. The unresolved
part is what the S2-created version **means**, its eligibility for other modules, and how the
existing publication UI represents a pre-test freeze without claiming publication success.
ADR 0006 concerns software dependency/release pinning; it is not cited as an additional
Business lifecycle prohibition. Test Ready does not require a test already to have passed;
there is no claimed readiness circularity here.

### Risks if implemented without a decision

- Treating Frozen as Published could expose an untested candidate for Agent assembly or runtime.
- Reusing B15 publication success for freezing would falsely claim published capabilities.
- Treating publication as an implicit freeze would silently change the formal command semantics.
- Inventing an independent freeze action without a P0 exception would violate formal action
  discipline, even if its layout used existing components.

### Options — neither applied

**A — distinguish freezing from publication (recommended), approve A1 + A2 together.**

**A1 — version semantics.** Define Business Version as an immutable candidate/publication
artifact with an explicit, separately recorded release lifecycle. S2 creates `Frozen`, not
`Published`. Freeze requires deterministic Test Ready facts: Design Ready plus all required
test dependencies resolved, version-pinned and validated, with no unresolved confirmation,
missing mandatory dependency or conflict. A test pass is subsequent evidence, not a freeze
prerequisite. Unavailable authoritative resource evidence cannot be substituted by a Mock
record for a real ready claim; fixture-backed acceptance remains explicitly synthetic.

Later publication may reference the same immutable ID/content/dependency hash; it must not
rewrite the frozen snapshot. Release evidence/lifecycle is separate from immutable payload.
S2 does not implement the publication command, production approval, Agent assembly eligibility,
capability execution or runtime. A Frozen version never implies Published Business Capability,
Production Ready, deployment or permission to execute. Follow-up draft edits produce new
revisions/candidates; existing versions and future instance pinning remain intact.

**A2 — bounded UI exception.** Permit a `冻结用于测试` action and an explicitly labelled Frozen
result in the existing Business Designer version/readiness context using existing layout and
components. No new page, navigation item or redesign. Preserve the meaning of existing B12/B15
publication controls/results and existing Mock publication behavior. Real S2 freezing must not
show a publication-success result or mint Published capabilities. Record this as an approved P0
extension to the frozen mapping, not a claim that the unchanged Figma board already contains
the new action. Do not modify the Figma file.

**B — preserve the current published-only Business Version definition.** S2 stores an immutable
draft revision/test-candidate snapshot under a distinct concept; Business Version creation stays
with publication in a later authorized phase. Preserve the current publication UI. This changes
the requested S2 acceptance: its last step is a frozen candidate revision, not Business Version.
It therefore also needs explicit approval; it cannot be selected as an implementation shortcut.

Decision requested: approve **A (A1 + A2)**, choose **B**, or supply another explicit lifecycle/UI
rule. Approval concerns only this distinction, not runtime, dependencies, global-resource
creation or an expansion of existing S1 administrator privileges.

### Impact, compatibility, rollout and rollback

- Domain: clarify Draft/Revision/Frozen/Published and immutable-content versus release evidence;
  update the owning Domain/Product baseline and `CONTEXT.md` only after approval.
- UI: only A2 extends formal action coverage; update the frozen UI rules and Business mapping
  with the approved exception. Other Figma controls and anti-drift prohibitions remain frozen.
- API/data: additive S2 DTOs/schema/migration and explicit freeze receipt/hash; no destructive
  change to S1 contracts or migration history. No implementation shape is frozen by this report.
- Security: re-use current S1 authorization and current-user lifecycle checks for every public
  operation. New modeling actions do not silently enter the finite bootstrap administrator grant.
  AI proposals neither grant permissions nor create global resources. No secrets in snapshots.
- Dependencies/operations: existing approved packages and platform-owned PostgreSQL only;
  audit/Outbox share the Business mutation transaction. No Flowable, DSH or external execution.
- Existing data: no S2 tables yet; no candidate conversion, reclassification of existing published
  versions or instance migration is authorized. Mock fixtures do not become production records.
- Rollout: approved baseline/mapping first, then contract-tested backend slices, then opt-in real
  Business frontend wiring while other modules retain Mock/Hybrid.
- Rollback: stop exposing new S2 writes and retain immutable/audit facts; schema teardown only in
  the guarded disposable test database. Do not automatically remove populated production data.

### Required validation after approval

Use public Domain/Application/Repository, HTTP, migration and browser seams. Prove frozen content
and dependency hash cannot change; release evidence cannot mutate payload; Frozen cannot be
mistaken for Published capability or Production Ready. Prove invalid/unresolved proposals cannot
freeze, current disabled actors fail closed, denied direct API calls fail, optimistic conflicts
preserve drafts and audit/Outbox roll back atomically on failure. Browser assertions distinguish
freeze from publication and retain F9 prohibitions. Add PostgreSQL migration/rollback tests,
full S1 regressions, frontend lint/typecheck/test/build and dynamic-business acceptance. No tests
are removed or weakened. Runtime publication/promotion is not implemented merely to test S2.

## Authorized checkpoint plan

1. CP1: record approved baseline exception and contract/test matrix; specify public seams.
2. CP2: Business/Draft/Revision and typed Blueprint vertical slice, PostgreSQL migration,
   optimistic locking and transactional audit/Outbox, S1-protected API.
3. CP3: proposals/confirmation, resource resolution and binding, Knowledge/Capability requirements,
   typed workflow/rule/status/schema/configuration validation through the same mutation boundary.
4. CP4: deterministic readiness, dependency/impact queries, approved immutable freeze semantics.
5. CP5: existing Business Center/Designer real API integration and browser/Figma comparison.
6. CP6: procurement and ticket fixtures, then a new third-business definition not preloaded during
   Core implementation; full validation, security/compatibility review and local final handoff.

Each implementation checkpoint requires relevant tests, explicit-path staging and full staged-diff
review before its local commit. No S3 work follows automatically.

## Archived pre-approval handoff (superseded)

| Required field | Current result |
| --- | --- |
| TASK / STATUS | S2 Business Modeling Core / FAIL: unresolved CR-S2-001 blocks implementation. |
| BRANCH / COMMITS / CHECKPOINTS | New S2 branch above; CP0 report-only local checkpoint. |
| BUSINESS DOMAIN / DRAFT / REVISION MODEL / BLUEPRINT MODEL | Requested scope recorded; unchanged/unimplemented. |
| AI MODELING CONTRACT / RESOURCE RESOLUTION | Unimplemented; no provider or global asset mutation. |
| KNOWLEDGE REQUIREMENT / CAPABILITY REQUIREMENT | Unimplemented; generated-only and requirement/asset separation preserved. |
| WORKFLOW DEFINITION / BUSINESS RULE / STATUS MODEL / DATA / UI SCHEMA | Unimplemented; no runtime or fixed vertical model. |
| READINESS ENGINE / DEPENDENCY GRAPH | Unimplemented; no readiness or integration acceptance claim. |
| BUSINESS VERSION / BUSINESS CAPABILITY | Await CR-S2-001; no new states or publication behavior applied. |
| AUTHORIZATION INTEGRATION / FRONTEND INTEGRATION | S1 and existing frontend untouched. |
| MIGRATIONS / API / CONTRACTS | None added, changed or executed. |
| TEST RESULT | S2, PostgreSQL, browser, frontend and S1 regression checks not run for this report-only stop; previous S1 results are not S2 evidence. |
| DYNAMIC BUSINESS ACCEPTANCE | Not run; third-business definition has not been selected/preloaded. |
| BASELINE VALIDATION | `python tools/validate_baseline.py`: PASS on 2026-09-22; all ten canonical files and required authority/guardrail/evidence links present. |
| SECURITY FINDINGS | Risk identified: conflating Frozen with Published could grant downstream eligibility; no code changed and no exploit/production audit claimed. |
| FILES | Only `docs/tasks/S2-business-modeling-core.md`. |
| ARCHITECTURE DECISIONS | None adopted; A1/A2 and B remain proposals. |
| LIMITATIONS / DEFERRED ITEMS | Entire S2 implementation awaits the scoped product decision; runtime and S3 remain excluded. |
| NEXT READY | User decision on CR-S2-001, then resume S2 only. |

The domain-modeling skill was used to expose the terminology/state boundary; Figma design-to-code
guidance required checking live B12 instead of inferring publication behavior from a Mock page.
These checks found a product decision, not an ordinary missing API. The mandatory stop therefore
applies before implementation, per `docs/baseline/EXECUTION_PROTOCOL.md:29–62`.
