# Frontend F9 — Conformance Audit & Correction

## Authorization and safety

The F9 request authorizes frontend corrections against frozen product rules and live formal Figma. No Backend Domain Contract/schema/migration/API changes, S1-03, new dependencies, Figma writes or remote push. Existing docs/PROJECT_STATUS.md, Phase 3 task docs and spikes/** changes remain protected.

- Repository: D:\project\agent-business-platform.
- Branch: codex/frontend-f9-conformance-correction.
- Starting HEAD: f75c3df806f8724ce43cbb14abe98b28196657e8.
- Figma: P3nNWP4bZcvk4AezStR52E.

## Current result — 2026-09-22

**Overall STATUS: FAIL — correction and browser acceptance not yet complete.**
F9-01 full source/code audit completed:36 formal Page groups /169 boards, live metadata plus Design Context and screenshots. Supporting H01–H18 and14 shared component variant sets read; no full-conformance claim.

The earlier tool quota blocker was cleared by a successful read check and the user's “继续 F9”. One transient transport interruption was paused and then recovered through an ordinary read check. No quota workaround or cached substitute was used.

The user-approved D01 exception remains narrowly scoped: replace undefined Business progress percentages with evidence-based fact/readiness states, preserve the surrounding formal layout, do not modify Figma. No further approval for this decision is needed.

## Checkpoints

| Stage | Scope | State |
| --- | --- | --- |
| F9-01 | Complete live design/source/code audit and169-board matrix | Complete; cc9ca23 |
| F9-02 | Frozen UI Rules | Complete; checkpoint ready |
| F9-03 | Navigation / CTA | Pending |
| F9-04 | Business / Agent | Pending |
| F9-05 | Resource / Knowledge / Test | Pending |
| F9-06 | Runtime / Security / System | Pending |
| F9-07 | User side / H5 | Pending |
| F9-08 | Visual and interaction QA | Pending |
| F9-09 | Anti-drift checks | Pending |
| F9-10 | Final regression / handoff | Pending |

Implementation has not started at this audit checkpoint. Every stage requires current lint/typecheck/test/build and scoped local commits. Do not stage .local or protected dirty paths.

## Audit deliverables

- [Full169-board audit](../frontend/F9-CONFORMANCE-AUDIT.md): expected/current CTA, tabs, state, terms, visual/functional differences, severity and required fixes.
- [Figma implementation map](../frontend/FIGMA_IMPLEMENTATION_MAP.md): Page/Board→route→React/shared components→public Service/Repository→mode→implementation/visual QA state.
- Supporting ignored evidence remains under .local/frontend-f9/audit; not part of commits.
- Code Connect queries are seat/plan restricted; mapping existence is UNKNOWN. The repository mapping is not Code Connect verification.

## Validation

2026-09-22 baseline pnpm run ci: lint PASS; typecheck PASS;12 test files /28 tests PASS; build PASS. Known bpmn-js >500KB chunk warning remains. Green baseline is not product acceptance.
Backend regression and F9 browser QA have not run at this checkpoint. Do not relabel prior F8 results.

Tests remain bounded by the user-confirmed public frontend Service/Repository contract and browser-visible operations; existing Backend S1 regressions run unchanged.

## Main correction groups

Generated-only Knowledge Requirements; explicit version/coverage/access knowledge binding; retrieval is not validation; source/capability provenance; Business modeling and shared Blueprint revisions; Agent assembly boundary; exact version release gates; Runtime object/revision/actor/task rules and event verification; additive role assignment; trusted identity evidence; unified user-side schema with full H5; formal shell/CTA/components and error states.

Ordinary missing Backend capability goes to BACKEND_CONTRACT_GAPS.md and approved Mock Repository, not new Backend work or a stopping condition. Newly material product/permission/state architecture conflicts still stop for user decision.

## Required report at this checkpoint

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
