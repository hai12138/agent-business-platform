# 全站页面与弹窗提示文案精简

Status: **PASS_WITH_LIMITATIONS**. User explicitly requested a whole-product cleanup of redundant development
explanations in pages/dialogs, referring to the existing Figma design and keeping the UI concise.
Task branch: `codex/ui-copy-cleanup-20261103`; entry: `97a1942`.

## Scope and authority

Use the existing formal Figma file `P3nNWP4bZcvk4AezStR52E`, repository board/route map and current
approved P0 extensions. Read-only Figma session `80982f76-8c29-43cb-b55e-51b5e08fedb0`.
This request authorizes deleting redundant static explanation blocks and shortening assistance
copy throughout Web/H5 pages and dialogs, including earlier delivery-only wording. It does not
change workflow, permissions, requests, confirmation gates, version selection, navigation or assets.
No Figma writes, backend/schema/dependency changes, model calls or business-data mutations.

Keep actionable errors, missing-feature states, pending/unknown outcomes, exact object/version and
source facts, real-versus-preview disclosure, payment consent and destructive-operation impact.
Remove repeated implementation lectures; use concise task language where information remains useful.
Do not hide all Alerts/hints with CSS, suppress backend errors, or substitute success for unavailable
functionality. Maintain accessible labels, keyboard/focus handling and existing conditional guards.

Sources: canonical README, CONTEXT, Project Status and prior work-order execution record;
Product/UI/Frozen UI/Execution/DoD baselines, F9 map and rules, current components and public contracts.
The old W19-a wording slice is historical context, not a restriction on this newly authorized global
copy task. P0 > P1 > P2 > P3 > P4 remains; semantic changes outside copy require a separate decision.

## Protection and validation

Reuse the attached current source checkout, preserving all 20 existing modified Python/integration
paths and the untracked node_modules link. Root checkout is an older branch and is not source.
Private before hashes, text inventory and screenshots stay outside Git. Never merge into release/v1,
push, reset, clean or open a PR. Stage explicit owned paths only.

Inventory static paragraphs, explanatory Alerts, page/card descriptions and field hints; inspect
conditional copy separately. Check representative formal screens across Business, Agent, resources,
roles, models, runtime, publication and user-facing flows. Reuse existing components/styles/assets.
Run relevant tests plus Web typecheck/lint/full tests/build and baseline/diff validation. Preserve
behavior assertions; adapt wording assertions to the revised product text. Inspect browser desktop,
narrow-screen and dialogs using current local services, without submitting domain writes. Sync only
reviewed changed Web paths with before backups; retain runtime-only differences and one-off controls.
Report actual coverage, any unrun checks and Human visual approval separately. Stop at scoped handoff.

## Implemented result

86 product components and 44 existing test files changed. Removed redundant development explanations
from pages, cards, fields and dialogs across Business, Agent, Knowledge, integrations, roles/security,
models, release/testing, Runtime and Web/H5 work views. Removed explanation-only cards and duplicated
count disclaimers; kept one concise visibility boundary for dashboard metrics. Shortened real status,
error and confirmation text without changing the represented result. User-authored descriptions,
historical records and source quotes remain data rather than cleanup targets.

The initial inventory covered 751 static copy nodes in 100 files, followed by a separate review of
conditional/dynamic copy and actual browser pages. No blanket hiding or notification suppression was
introduced. For example, repeated server-revalidation/authorization lectures were removed, while
uncertain receipts, unsupported processing formats, actual read-only restrictions, exact policy
scope and model-fee/destructive confirmations remain explicit.

Read-only Figma references inspected (11 representative formal boards; not a claim of inspecting
all 169 mapped boards):

| Area | Formal board |
| --- | --- |
| Dashboard D01 | [9:2](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-2) |
| Business designer B03 | [9:10](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-10) |
| Agent assembly A03 | [28:343](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-343) |
| Knowledge K01 | [9:5](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-5) |
| Model creation M02 | [36:177](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-177) |
| Runtime confirmation R02 | [36:186](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-186) |
| Roles O02 | [9:12](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-12) |
| Import I02 | [36:180](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-180) |
| Testing T01 | [9:6](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-6) |
| Release P02 | [36:184](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-184) |
| Conversation U01 | [36:807](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-807) |

## Validation and local delivery

- Full Web suite: **4,051 passed, zero failures/skips**. Initial wording assertion failures were
  corrected to the concise copy or absence of the removed explanation; existing permission,
  idempotency, receipt recovery, call-count and workflow behavior assertions remain. Test count is
  unchanged. Failed intermediate results are retained as private evidence.
- Web typecheck, ESLint (`--max-warnings 0`) and production build: **PASS**. The build still emits
  the existing large-chunk advisory; this task does not introduce code splitting.
- AST comparison: all 1,345 interactive elements and 1,391 interaction/guard attributes unchanged.
  Of 1,464 handlers, four differ only in notice/error string literals; their control flow is unchanged.
- Current-service Chrome review: desktop at 1440px and narrow views at 390px; dashboard, designer,
  capabilities, Agent assembly/create, knowledge, model list/create, data-source list/create,
  platform roles, Agent detail, completed Runtime and H5 work. Narrow dialogs scroll vertically and retain footer
  actions; inspected pages have no root horizontal overflow. Loading captures were superseded with
  settled observations. This is agent visual inspection, not Human visual acceptance.
- Existing F9 product-observation checks reused on current-service DOM captures: zero violations in
  13 sampled observations. This does not claim the entire standalone F9 harness was rerun.
- Synced only the 86 reviewed product files to the running local Web with before backups and hash
  verification. Preserved the runtime-only one-off binding control. API, realm, database and business
  records were not changed. Source, tests and documentation contain no new one-off business IDs.
- Baseline validator and final whitespace/diff validation: **PASS**.
- All 20 protected dirty paths match their entry hashes. Root untracked files and node_modules were
  not staged or cleaned. `release/v1` stays at `8282895`; no merge, push or PR.

Private evidence root: `.local/ui-copy-cleanup-20261103/` in the original local checkout. It contains
copy inventory/decisions, before snapshots, complete diff, behavior audit, final test JSON/logs,
runtime sync manifest and desktop/narrow browser captures. No generated evidence is committed.

## Limitations, conflicts and stop

No unresolved scope conflict. UI/backend contracts, permission catalogs and dependency admission
facts were not redefined. This task is not a new work-order, K01 or GATE-DEP-01 acceptance claim.

Not run: backend/full-repository independent integration suites, network fault injection, live model
calls, destructive workflows, or a new whole-product Human visual acceptance. The standalone browser
harness was not launched; current authenticated Chrome was used for scoped visual/DOM checks. All
169 formal boards and every transient error state were not individually visited. Existing
user-authored long descriptions and required impact/permission/unknown-result information remain.

Next ready: review the updated local pages and this cleanup checkpoint. Stop at this handoff; no
additional phase, deployment or release merge is implied.

## Changed product files

All paths below are relative to `apps/web/src/features/`:

- `AgentConfigurationEditor.tsx`
- `AgentModelWorkspace.tsx`
- `AgentWorkspace.tsx`
- `AnalystProposalReview.tsx`
- `AnalystProposalRevision.tsx`
- `AnalystQuestionCard.tsx`
- `BusinessAgentShared.tsx`
- `BusinessCapabilityEditor.tsx`
- `BusinessCapabilityView.tsx`
- `BusinessCatalogBindings.tsx`
- `BusinessDependencyEvidence.tsx`
- `BusinessDetailWorkspace.tsx`
- `BusinessModelingEvidence.tsx`
- `BusinessPolicyForm.tsx`
- `BusinessPolicyPanel.tsx`
- `BusinessPolicySelection.tsx`
- `BusinessResourceGap.tsx`
- `BusinessRoleCapabilityGrant.tsx`
- `BusinessVersionComparison.tsx`
- `BusinessWorkspace.tsx`
- `CapabilityTestDialog.tsx`
- `ContentLiveActions.tsx`
- `ContentProcessingStatus.tsx`
- `ContentPublicationReview.tsx`
- `ConversationActionPanel.tsx`
- `Dashboard.tsx`
- `DeploymentPolicyEditor.tsx`
- `EndUser.tsx`
- `Governance.tsx`
- `GranularRolePolicyEditor.tsx`
- `IntegrationConfigurationDialogs.tsx`
- `IntegrationWorkspace.tsx`
- `KnowledgeSources.tsx`
- `KnowledgeWorkspace.tsx`
- `LoginView.tsx`
- `ManualIdentityBinding.tsx`
- `ManualModelProbe.tsx`
- `ModelBatchVerification.tsx`
- `ModelCredentialPicker.tsx`
- `ModelEnableAction.tsx`
- `ModelFormConnection.tsx`
- `ModelProbeReadiness.tsx`
- `ModelRegistryView.tsx`
- `ModelVerification.tsx`
- `PermissionTreeEditor.tsx`
- `PortalWorkspace.tsx`
- `RealAgentBuilder.tsx`
- `RealAgentDetail.tsx`
- `RealAgentMyWork.tsx`
- `RealAgentRuntimeTest.tsx`
- `RealAgents.tsx`
- `RealBusinessCapabilityEditor.tsx`
- `RealBusinessPublication.tsx`
- `RealCapabilityState.tsx`
- `RealDashboard.tsx`
- `RealLoginView.tsx`
- `RealModelCredentials.tsx`
- `RealModelPolicy.tsx`
- `RealModelRegistry.tsx`
- `RealOrdinaryConversation.tsx`
- `RealPluginRegistry.tsx`
- `RealRequirements.tsx`
- `RealRoleViews.tsx`
- `RealRuntime.tsx`
- `RealRuntimeTest.tsx`
- `RealSchemaDiscovery.tsx`
- `RealSecurityDirectories.tsx`
- `RealSecurityMetadataEditors.tsx`
- `RealUserRuntime.tsx`
- `ReleaseCandidate.tsx`
- `ReleaseWorkspace.tsx`
- `RoleEditor.tsx`
- `RoleImport.tsx`
- `RuntimeCallback.tsx`
- `RuntimeDetail.tsx`
- `RuntimeEndUserFrame.tsx`
- `RuntimeInteraction.tsx`
- `RuntimeRoleEditor.tsx`
- `RuntimeTracePanel.tsx`
- `SavedModelKey.tsx`
- `Security.tsx`
- `SecurityActions.tsx`
- `System.tsx`
- `TestWorkflowDeploy.tsx`
- `TestingWorkspace.tsx`
- `UserProfileEditor.tsx`

## Updated existing copy assertions

- `AgentLifecycle.flow.test.tsx`
- `AgentModelWorkspace.test.tsx`
- `AgentWorkspace.test.tsx`
- `BusinessCatalogBindings.test.tsx`
- `BusinessInterview.test.tsx`
- `BusinessRoleCapabilityGrant.test.tsx`
- `ContentLiveActions.test.tsx`
- `ContentPublicationReview.test.tsx`
- `DashboardGovernanceDisplay.test.tsx`
- `EndUser.test.tsx`
- `ImportDisplay.test.tsx`
- `IntegrationConfigurationDialogs.test.tsx`
- `IntegrationWorkspace.test.tsx`
- `KnowledgeWorkspace.test.tsx`
- `ManualIdentityBinding.test.tsx`
- `ManualModelProbe.test.tsx`
- `ModelEnableAction.test.tsx`
- `ModelFormConnection.test.tsx`
- `ModelPreviewDisplay.test.tsx`
- `PortalWorkspace.test.tsx`
- `RealAgentBuilder.test.tsx`
- `RealAgentDetail.test.tsx`
- `RealAgentMyWork.test.tsx`
- `RealAgentRuntimeTest.test.tsx`
- `RealAgents.test.tsx`
- `RealBusinessPublication.test.tsx`
- `RealCapabilityState.test.tsx`
- `RealDashboard.test.tsx`
- `RealModelCredentials.renewal.test.tsx`
- `RealModelCredentials.test.ts`
- `RealModelRegistry.test.tsx`
- `RealOrdinaryConversation.test.ts`
- `RealPluginRegistry.test.tsx`
- `RealRequirements.test.tsx`
- `RealRuntime.test.tsx`
- `RealRuntimeTest.test.tsx`
- `RealSecurityDirectories.test.tsx`
- `RealSecurityMetadataEditors.test.tsx`
- `RealUserRuntime.test.tsx`
- `RoleDisplay.test.tsx`
- `RuntimeInteraction.test.tsx`
- `RuntimeRoleEditor.test.tsx`
- `SavedModelKey.test.tsx`
- `SecurityDisplay.test.tsx`
