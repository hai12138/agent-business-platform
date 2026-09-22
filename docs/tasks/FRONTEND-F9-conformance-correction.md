# Frontend F9 — Conformance Audit & Correction

## Authorization and safety

The F9 request authorizes frontend corrections against frozen product rules and live formal Figma. No Backend Domain Contract/schema/migration/API changes, S1-03, new dependencies, Figma writes or remote push. Existing docs/PROJECT_STATUS.md, Phase 3 task docs and spikes/** changes remain protected.

- Repository: D:\project\agent-business-platform.
- Branch: codex/frontend-f9-conformance-correction.
- Starting HEAD: f75c3df806f8724ce43cbb14abe98b28196657e8.
- Figma: P3nNWP4bZcvk4AezStR52E.

## Current result — 2026-09-22

**Overall STATUS: PASS_WITH_LIMITATIONS — authorized frontend correction and acceptance complete.**

Final result: [F9 final acceptance](../frontend/F9-FINAL-ACCEPTANCE.md). Current map contains169 unique boards /36 groups; required17 representatives all PASS_WITH_MINOR_DIFFERENCE, with no remaining HIGH/MEDIUM finding. Frontend lint/typecheck/build PASS,52 files /222 tests PASS, production Anti-Drift29/29 and negative fixture1/1 PASS, all19 tracked browser runners PASS. Backend unchanged25 tests including4 PostgreSQL integrations PASS. No new dependencies, Backend change, S1-03, Figma write or remote push. Known preview/format/font/layout/size limits are explicit; no production authorization or169-pixel-equality claim.
F9-01 full source/code audit completed:36 formal Page groups /169 boards, live metadata plus Design Context and screenshots. Supporting H01–H18 and14 shared component variant sets read; no full-conformance claim.

The earlier tool quota blocker was cleared by a successful read check and the user's “继续 F9”. One transient transport interruption was paused and then recovered through an ordinary read check. No quota workaround or cached substitute was used.

The user-approved D01 exception remains narrowly scoped: replace undefined Business progress percentages with evidence-based fact/readiness states, preserve the surrounding formal layout, do not modify Figma. No further approval for this decision is needed.

## Checkpoints

| Stage | Scope | State |
| --- | --- | --- |
| F9-01 | Complete live design/source/code audit and169-board matrix | Complete; cc9ca23 |
| F9-02 | Frozen UI Rules | Complete; e7e9e24 |
| F9-03 | Navigation / CTA | Complete; visible route/CTA and production anti-drift PASS |
| F9-04 | Business / Agent | Complete with recorded LOW differences;40 current rows and5 representative comparisons |
| F9-05 | Resource / Knowledge / Test | Complete;36 states, bounded imports and public contracts PASS |
| F9-06 | Runtime / Security / System | Complete with preview limits; release concurrency, state evidence and overview QA PASS |
| F9-07 | User side / H5 | Complete; stable histories, atomic confirmation, persisted retry and H5 branches PASS |
| F9-08 | Visual and interaction QA | Complete;17 required representatives PASS_WITH_MINOR_DIFFERENCE |
| F9-09 | Anti-drift checks | Complete; final production29/29 and negative fixture1/1 PASS |
| F9-10 | Final regression / handoff | Complete with explicit limitations; local final checkpoint, no push |

Implementation is frozen after final integration. Completed stages use the recorded public-contract, browser and visual evidence, not smoke coverage alone. Every implementation checkpoint passed lint/typecheck/test/build. Do not stage .local or protected dirty paths, and do not start the next phase automatically.

## Audit deliverables

- [Full169-board audit](../frontend/F9-CONFORMANCE-AUDIT.md): expected/current CTA, tabs, state, terms, visual/functional differences, severity and required fixes.
- [Figma implementation map](../frontend/FIGMA_IMPLEMENTATION_MAP.md): Page/Board→route→React/shared components→public Service/Repository→mode→implementation/visual QA state.
- Supporting ignored evidence remains under .local/frontend-f9/audit; not part of commits.
- Code Connect queries are seat/plan restricted; mapping existence is UNKNOWN. The repository mapping is not Code Connect verification.

## Validation

Final validation supersedes the chronological checkpoints below: frontend52 files/222 tests, lint/typecheck/build,19 browser runners, production guard29 plus negative1 PASS. Backend Ruff/mypy29 files and pytest25 including4 database tests PASS. Final report records exact evidence and limitations. Only local commits; user acceptance is next.

Post-checkpoint d5de307ba7dccc917754187158084788cb800c7a: L01–L04 seven browser groups PASS; bounded I02 YAML/local-reference import34 public resource tests and3 actual-upload browser groups PASS. Read-only Repository revision preconditions reject stale or removed dependencies atomically. Shared F8 interaction regression, including original editor/contrast/focus assertions, PASS after formal-route updates and real touch/contrast fixes. O01/O05/P01/P02 and Business/Agent current-map corrections remain underway; full current CI and final17 representative QA are not yet declared. No push or Backend/dependency changes.

11:44 follow-up: lint/typecheck/build PASS;45 files /163 tests PASS; production Anti-Drift29/29 +negative fixture1/1 PASS. D01/header, M01, U01/U06, R10/R13 corrections are locally validated. No Backend/dependency/protected-path edits. Overall remains FAIL because I02 YAML, P02 new-candidate completion, L01 precise layout and final current-map/representative QA closure are still pending. Earlier implementation checkpoint is ad0423fd31dcb0539522e767ca6d75a1d68d480d; no remote push.

Latest correction detail: [F9 correction progress](../frontend/F9-CORRECTION-PROGRESS.md). 11:14 local frozen snapshot: lint/typecheck PASS,43 files /152 tests PASS,production build PASS,production Anti-Drift29 checks +negative fixture PASS. Import/source authority7 browser checks, bounded XLSX13 tests/22 browser assertions, Release13 tests/3 browser scenarios, model/credential6 browser groups PASS. This is a local implementation checkpoint, not final acceptance. Runtime result states, dedicated conversation history/failed-attachment retry and remaining per-board visual differences still need closure.

2026-09-22 baseline pnpm run ci: lint PASS; typecheck PASS;12 test files /28 tests PASS; build PASS. Known bpmn-js >500KB chunk warning remains. Green baseline is not product acceptance.
2026-09-22 09:09 local integrated frontend snapshot: lint PASS, typecheck PASS, 30 files / 98 tests PASS, production build PASS. Further test-first corrections are still in progress; this is a checkpoint observation, not the final count or completion claim. Main and BPMN bundles exceed 500 KB before compression.

Backend unchanged regression: Ruff PASS; mypy 29 source files PASS; pytest 21 PASS / 4 integration tests skipped without a database. Then the existing digest-pinned PostgreSQL test image (already cached, --pull never) was started through the existing isolated Compose file: 4 integration tests PASS, 20 deselected. The dedicated tmpfs container/network were removed afterwards; only reproducible test data was discarded. validate_s0 PASS_WITH_LIMITATIONS with the same four pre-existing limitations.

Tests remain bounded by the user-confirmed public frontend Service/Repository contract and browser-visible operations; existing Backend S1 regressions run unchanged.

## Main correction groups

Generated-only Knowledge Requirements; explicit version/coverage/access knowledge binding; retrieval is not validation; source/capability provenance; Business modeling and shared Blueprint revisions; Agent assembly boundary; exact version release gates; Runtime object/revision/actor/task rules and event verification; additive role assignment; trusted identity evidence; unified user-side schema with full H5; formal shell/CTA/components and error states.

Ordinary missing Backend capability goes to BACKEND_CONTRACT_GAPS.md and approved Mock Repository, not new Backend work or a stopping condition. Newly material product/permission/state architecture conflicts still stop for user decision.

## Integration notes — 2026-09-22

- A new F9 local preview namespace, abp.preview.f9.v2, starts from the formal synthetic fixture. Prior abp.preview.v1 data is left intact, not overwritten/deleted or claimed migrated. Old preview edits are not automatically merged into the new F9 schema.
- Repository commit atomically validates all revisions and persists related updates/creates; failed persistence does not mutate in-memory state. Business publication exposes only explicitly declared Capability Draft contracts, with exact source Business version/revision, never every internal workflow node.
- Generated Knowledge Requirements have a public analysis/change entry point; generic create is denied. Index retrieval alone is not human validation. Business/Agent revision drafts clear obsolete verification facts.
- Preview Session uses a stable Platform User ID, rechecks enabled/human on commands, stores no password/token, and preserves business drafts on exit. The independent synthetic role.manage grant is not inferred from a Business Role and is not a production permission engine.
- Generic Interaction Schema drives draft editing, field validation, read-only calculated amounts and explicit confirmation. Confirming writes one instance and its task atomically; repeat/stale/other-actor submissions fail closed. The procurement schema remains synthetic data, not a per-business frontend page.
- Existing conversation regression assertions were strengthened for stable applicant ID and recomputed read-only amount, while preserving duplicate-submission and instance-count assertions; fixture inputs now come from the public schema projection.
- No manifest/lockfile or Backend schema/API changes. One verification command accidentally invoked npx from repository root; it executed ESLint 10.11.0 via a temporary npm entry and then failed on the wrong file path. Whether npm reused or downloaded cache content was not established. Project dependency files stayed unchanged; no cache deletion or further npx invocation was performed. Subsequent checks use the existing project toolchain only.
- User/H5, exact visual comparisons, shared error states and final anti-drift acceptance remain open. No overall PASS or full169-board conformance is claimed.

## Archived audit-only report (F9-01; not current implementation status)

| Field | Result |
| --- | --- |
| TASK | F9 Frozen Product Spec + Figma Full Conformance Audit & Correction |
| STATUS | FAIL — implementation and browser acceptance pending |
| BRANCH | codex/frontend-f9-conformance-correction |
| COMMITS | Audit checkpoint to be recorded by git log; no push |
| FIGMA ACCESS RESULT | Restored; live169 contexts complete; Code Connect separately restricted |
| FIGMA PAGES AUDITED |36 formal groups |
| FIGMA BOARDS AUDITED |169 metadata/context/screenshots inspected |
| PRODUCT RULES AUDITED |14 frozen rules + H01–H18 shared rules |
| SPEC VIOLATIONS FOUND | Complete pre-correction matrix; findings grouped above |
| SPEC VIOLATIONS FIXED |0 at audit checkpoint |
| CTA VIOLATIONS | Manual requirement create, generic Business bypass, module-inappropriate CRUD, invented scenario controls |
| TERMINOLOGY VIOLATIONS | Capability provenance, readiness and status vocabulary need correction |
| KNOWLEDGE REQUIREMENT RESULT | Generated-only design confirmed; implementation corrections pending |
| BUSINESS CENTER RESULT |40 joint Business/Agent boards audited; corrections pending |
| AGENT CENTER RESULT | Exact version, Required/Extra Knowledge and model policy gaps confirmed |
| RESOURCE CENTER RESULT |36 Resource/Test boards audited; lifecycle and binding corrections pending |
| RUNTIME RESULT |64 Runtime/Release/Security/System boards audited jointly; corrections pending |
| SECURITY RESULT | Additive roles, identity conflict, scoped export and unsupported API-console differences recorded |
| USER SIDE RESULT |28 Login/User/H5/Shared boards audited; confirmation/H5 corrections pending |
| FIGMA → ROUTE → CODE MAPPING |169-row mapping documented |
| VISUAL QA | Source screenshots inspected; browser comparisons not run |
| ANTI-DRIFT TESTS | Pending |
| TEST RESULT | Frontend baseline ci PASS; Backend/browser not yet run |
| DEPENDENCIES |0 added; lockfiles unchanged |
| FILES | Audit, mapping, task record; ignored evidence excluded |
| REMAINING DIFFERENCES | All pre-correction findings remain open |
| LIMITATIONS | Code Connect unavailable; no Backend or real external integration claims; font unbundled |
| LOCAL PREVIEW COMMAND | pnpm --dir apps/web dev |
| NEXT READY | F9-02 rules, then ordered frontend correction stages |
