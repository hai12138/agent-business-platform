# F9 correction checkpoint — 2026-09-22

Overall **PASS_WITH_LIMITATIONS** for the authorized Mock/Hybrid frontend scope. The [final acceptance report](F9-FINAL-ACCEPTANCE.md) contains all required handoff fields,17 explicit representative visual verdicts and remaining limits. The original [source audit](F9-CONFORMANCE-AUDIT.md) preserves pre-correction findings; the [169-board map](FIGMA_IMPLEMENTATION_MAP.md) now describes current code, public seams and specific residuals, not the old baseline.

## Final integrated gate

2026-09-22 12:49 frozen application snapshot: lint/typecheck PASS;52 files /222 tests PASS; production build PASS (main862.79 KB/gzip247.48 KB, BPMN575.08 KB/gzip165.69 KB). Fresh production Anti-Drift29/29 plus negative fixture1/1 PASS. All19 tracked F9 browser runners PASS, including36 resource states, Login7, security overview4, imports7, XLSX22, desktop/H5 user chains and history. Existing F8 interactions PASS. Backend Ruff/mypy and25 unchanged tests including4 PostgreSQL integration tests PASS. No HIGH/MEDIUM residual in the current169-node matrix; all17 required representatives PASS_WITH_MINOR_DIFFERENCE.

Final corrections close L01–L04, I02 YAML/local refs, P01 honest multi-source aggregates, P02 explicit authorized confirmation with atomic read-set checks, O01/O05 fact-based overview, B01/B02/C01 structure, M13 shared feedback and safe snapshot summary. A02 read-only synthetic priority, bounded import syntax, source/sample/font differences, unavailable real integrations and bundle warning are disclosed limits. Earlier sections below are chronological checkpoint evidence, not current blockers.

## Stable regression observation

### Post-d5de307 correction slice (closed by final gate above)

Backend unchanged final rerun: Ruff PASS; mypy29 files PASS; root pytest25 PASS including4 PostgreSQL integration/migration tests. Used only the existing digest-pinned cached image with `--pull never` and the repository's dedicated tmpfs test database. The temporary test container/network were removed afterwards; only reproducible synthetic test data was discarded. validate_s0 remains PASS_WITH_LIMITATIONS with the same4 recorded S0 limitations.

- L01–L04: formal 704:744 columns and 440×720 login card; failure return no longer accidentally submits; two-action expired/SSO dialogs; expiry clears the preview actor immediately and an explicitly supplied registered internal return route resumes only after login. External return URLs are ignored. Seven browser groups PASS; passwords remain empty/read-only and no real OIDC is claimed.
- I02: bounded YAML + local-reference import, declarative request/response/auth/webhook candidate metadata, actual file-upload validation and G01 persistence receipt. Public resource tests34 PASS, YAML browser3 groups and original resource9 flows PASS. See bounded-subset notes in BACKEND_CONTRACT_GAPS.md; no new parser dependency.
- Repository: optional read-only revision preconditions are checked inside the same Mock commit lock as writes. Public RED→GREEN demonstrates a second workspace disabling the actor rejects the entire command without a receipt or channel mutation; success does not revise read-only dependencies; removed dependencies fail closed.
- Shared regression: existing F8 interaction checks now enter the formal flow tab before retaining all BPMN assertions and use the formal H5 route for H5 assertions. A new narrow-desktop touch assertion exposed and fixed a real sub-44px button. Amber/red/green small-text tints were minimally deepened to retain the existing4.5:1 contrast check (current minimum4.66); brand #0066CC unchanged. Keyboard, focus, reduced motion, notification, editor and320/390/768 user layout checks PASS.
- Latest root rerun: D01 browser3, Login7 and shared feedback4 groups PASS, zero reported page errors. Business/Agent, P01/P02 and O01/O05 corrections plus final current-map/representative QA and full integrated gate are still in progress. These scoped results do not supersede the full-suite count below until the next frozen run.

11:44 local follow-up snapshot: lint/typecheck/build PASS, **45 files /163 tests PASS**, production Anti-Drift29/29 and negative-fixture1/1 PASS. Main826.18 KB / gzip235.16 KB; BPMN575.08 KB / gzip165.69 KB. Latest import7, shared feedback4, navigation9, resource-final4, shell6 and dashboard3 browser groups PASS, with no reported page errors. Application changes are frozen for the next local checkpoint; this is not final conformance.

Closed in this follow-up: D01 main462px row and119px Business cards, exact Figma SVG exports, non-stretched status badges, repository-derived distinct role/Agent references, full current-user topbar; U01 stable conversation IDs/history/actor isolation and U06 persisted retry; R10 recorded stage/call/recovery evidence and R13 separate isolation receipt; M01 registry composition, query/count/selection/verification and M13 effective-policy deep link.

Newly confirmed residuals remain explicit: I02 OpenAPI upload currently handles JSON but not the formal YAML example; P02 new TEST candidates lack the current release-approval receipt and cannot finish release; L01 login column proportions/brand spacing/secondary action treatment still differ from its formal board. The next correction slice must address these, without new dependencies or invented approval architecture. Dataset counts/prior-week Agent snapshots remain unrecorded; D01 shows a neutral dash rather than fabricated numbers.

At 11:14 local, the frozen integrated frontend snapshot passed lint, typecheck, **43 files /152 tests**, and production build. Main797.03 KB and BPMN575.08 KB chunks retain the >500 KB warning. Production Anti-Drift29/29 PASS and its negative-fixture self-test PASS; no page errors. Latest shared/import/resource/model/shell/user browser runners all passed after shared modal corrections. Changes after this checkpoint need a new full gate. Existing Backend S1 regression was run unchanged earlier: Ruff/mypy PASS,21 non-database tests PASS,4 PostgreSQL integration tests PASS against the cached pinned test image. No backend files, schema, migrations, lockfiles or package manifests changed.

## Corrected public behavior and mapping

| Boards / area | Current code and public seam | Evidence / remaining |
| --- | --- | --- |
| D01 | Dashboard + DashboardService repository-derived metrics | Approved percentage exception uses evidence states, not a fabricated percentage; shell/browser checks passed |
| B01 / G05 | BusinessWorkspace, business-list.css; queryRecords + RecordListQuery |10 browser checks,2 query tests PASS; combined filters/count/pagination/reset and late-response discard; not a40-board signoff |
| B02–B19 / C01–C02 | BusinessWorkspace, BusinessDetailWorkspace, BusinessBlueprintGraph, CapabilityEditor, BusinessVersionComparison; business-workspace/publication services | Explicit Capability Draft provenance, shared Blueprint proposals, source-node generated Knowledge Requirements and atomic publication;40 Business/Agent entry-state coverage exists, exact per-board visual closure still pending |
| A01–A19 | AgentWorkspace, AgentModelWorkspace; agent-workspace services | Assembly-only, published Business Capability selection, exact versions and required/extra knowledge; no workflow/rule/permission editing |
| Resource/Test36 boards | IntegrationWorkspace, KnowledgeWorkspace, TestingWorkspace, resource-registry/testing-workspace |36 visible state inventory plus9 public browser flows; latest I05/I09/I15/T04 four-board refresh4/4 PASS,15 owned tests PASS; general pixel equality not asserted |
| U01–U19 (18 formal U boards) | EndUser, PortalWorkspace, user-side.css; interaction/conversation/user-workspace/session | Four complete desktop/H5 browser chains plus persistent failed attachment retry and stable history/continuation/actor-isolation browser coverage PASS,0 page errors. U12 uses formal login, not an automatic actor switch |
| G01/G02/G03 | SharedFeedback; repository atomic commit + preview model admission |4 browser checks PASS after actual success, cross-tab conflict, queue timeout; latest/unsaved input preserved, no queued Action. Formal titles/CTA labels corrected |
| O03/O16 | UserImport, OrganizationImport, ImportMapping; admin/import-workspace/organization-import |7 import browser checks PASS including full-path/source update, self-parent rejection, explicit user/unit source removal→Disabled without erasing history; mapping screens individually inspected. Bounded XLSX reader13 public tests +22 browser assertions PASS |
| O19 | RoleImport + role-import/security-config | Explicit CSV columns/status, duplicate preservation, no members or Business Binding; public and browser regression PASS. This remains preview configuration, not S1-03 |
| P02/P03/P09 | ReleaseWorkspace/Candidate/Results, ReleasePreflightChecks, DeploymentPolicyEditor; release-snapshot/release | Exact immutable classified snapshots, legacy opaque fail-closed and inherited policy corrections;13 public tests +3 browser scenarios/7 screenshots PASS. Scroll-contained evidence differs from illustrative sample; new TEST without recorded release approval remains blocked |
| R10/R13 | RuntimeTracePanel + CallbackIsolationResult + callback verification | Recorded-only projection and independent synthetic historical trace; separate rejected/duplicate receipt with audit reference;12 scoped public tests and3 browser groups PASS. No reconstruction of missing legacy spans, no repeat unknown-result write |
| M01/M02/M05/M09 | System, ModelGatewayStatus, ModelDraftVerification; system-admin | Public draft-only connection preview + gateway-status tab;5 browser groups PASS. Saving still creates unverified Draft; old model/production references unchanged |
| M18 | ModelCredentialPicker + credential-references + system-admin | Independent synthetic reference metadata; fresh actor/provider/environment/lifecycle recheck on selection/save/test;7 model/credential public tests PASS and6 model browser groups PASS including revocation after dialog open. No revoke/rotate management UI added |

## Source corrections, not new scope

- Live I05 requires a textual metadata relationship card, not a complex ER graph. I09 requires an input/request display, not a separate input-schema editor. I15 requires registry and dependency summaries, not a graph database/canvas. Earlier speculative demands are withdrawn.
- Live M18 provides a reference-selection action, not a revoke/rotate management workflow. The required revoked/unauthorized candidate states are independent metadata, not inferred from a source model. No credential revoke operation is added.
- Exact fixture row counts and example strings are not production defaults. Synthetic business completion, admission failure and release evidence are independent records, never created by mutating current historical facts just to show a state.
- Repository deletion now uses the same revision lock as updates. A public concurrency regression demonstrated both commands previously succeeded on one revision; now exactly one succeeds and the winning facts remain observable.

## Integrity and limitations

- Mock/Hybrid routes use public Contract/Repository/Service. API-only fails explicitly for missing capability; supported HTTP failures do not become mock success.
- Test seams remain browser-visible actions and public frontend Service/Repository contracts. No assertions removed to hide failures. Synthetic fixtures contain no real credentials/customer data.
- Figma remains unchanged. No new project dependency, backend endpoint, S1-03, DSH, Flowable or graph database. Code Connect remains unavailable because of plan/seat restrictions, not verified absent.
- Existing docs/PROJECT_STATUS.md, Phase3 task documents and spikes/** stay unmodified and excluded from checkpoint commits. .local evidence and generated artifacts stay ignored.
- A prior npx ESLint invocation used a temporary npm entry without separate installation approval; project manifests/locks did not change. Cache reuse versus download was not established. It is recorded in the task log and was not repeated or hidden.
- Visual correction is still open. Functional green and169 live source reads do not establish169 browser visual passes. No overall PASS is claimed.
- XLSX is a bounded import subset: one visible UTF-8 Transitional worksheet, plain cells,1 MiB archive,50 columns/500 data rows,2 MiB expanded part/8 MiB total. Formula/macro/external-link/encrypted/ZIP64/hidden/merged/ambiguous-number data is rejected; no legacy .xls or general Excel editor claim. The native parser performs no extraction, external request or formula execution.

## Evidence locations

Reusable browser guards are tracked under tools/frontend-f9-*.cjs and frontend-f9-antidrift.mjs. Runtime-provided Playwright is used only for local QA, not added to project dependencies. Anti-Drift uses Node/browser CDP and has production-build29 checks plus a failing-fixture self-test; missing browser fails instead of skipping. Remote CI execution has not been observed.

Ignored current evidence: .local/frontend-f9/audit/{business-g05-result,resources-final-qa,user-side-qa,system-model-draft-result}.md; imports/,shared/,resource-final/,user/,model-drafts/ screenshots; .local/frontend-f9-antidrift/ production reports. These paths are local evidence, not committed artifacts or externally published results.
