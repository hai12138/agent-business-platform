# Frozen UI Rules

## Single environment — CR-SINGLE-ENVIRONMENT (approved 2026-12-09)

[CR-SINGLE-ENVIRONMENT](../tasks/CR-SINGLE-ENVIRONMENT-20261209.md) makes the platform single-environment. The only environment value is
`TEST`; it is kept unchanged in stored records, hashes and contracts, and `PROD` can no longer be
created (validation and migration 0149). In this document, "TEST" means that single environment;
statements about PROD, TEST-to-PROD promotion and separately qualified per-environment bindings
are superseded. Pre-release test runs (test entry, test audience, routing evaluation, admin test
instances, candidate tests) are retained and are not an environment. The authorization scope
string `PLATFORM_AUTHORIZATION_ENVIRONMENT` is a separate concept and is unchanged.

## Approved independent Business policy exception — K01-BPP P4

[CR-K01-BPP-001 A–F](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md) narrowly
extends the Model/Egress-only B03 rule below: authorized contextual policy list/history/create/revise/
enable-disable and explicit capability selection/proposal/confirmation are allowed in the existing
dependency area. Follow the [UI baseline](UI_BASELINE.md) and [management contract](../../contracts/business-permission-policy.v1.md).
No new route, global Policy Center, Agent permission editor, Figma write or unrelated resource editor.
Definition save, enable, binding proposal, Human confirmation and actual execution grant are distinct.
Never present a management permit or metadata binding as authority to run a Business action.

History stays immutable; revise creates a version, create starts disabled and enable/disable require
separate impact confirmation covering all versions, even hidden references. An impact list is not a
complete public dependency inventory. Do not replace typed Business/Agent lifecycle states with this
policy enabled flag. New selection requires current eligible exact refs; old Frozen hashes stay fixed.
No preselection, auto-upgrade, raw authorization editor or generic policy expression is admitted.

Current server checks prevail over button visibility. Preserve same-Human inputs and explicit 409
recovery; isolate identity/Business changes and late replies. An uncertain write keeps its original
key/lock and permits only authorized receipt/current-state reads, not automatic or manual resubmission
of that unresolved command. Cancellation before submission writes nothing. Keyboard/modal/narrow-screen
acceptance requires later evidence; P4 documents this exception only and does not upgrade F9 verdicts.

CR-DEMO-17-ANALYST-QUESTIONS-001 (approved 2026-10-21) permits only the bounded B02 inline
question/option/custom-answer card, previous/next, summary/revision and explicit all-answer submit.
Retain the surrounding layout, free-text input and existing send/identity/unknown-write guards;
no implicit selection, model call on navigation, Proposal confirmation or stale-set resubmission.
Legacy questions remain usable without invented options. See the owning UI baseline and
`contracts/business-analyst-questions.v1.md`; this exception does not edit Figma or claim acceptance.

These rules are the canonical P0 UI guardrails consolidated from F9. The detailed evidence and
per-board residuals remain in `docs/frontend/`.

## Product invariants

1. **Generated Knowledge Requirements.** Business analysis/change generates Knowledge Requirement.
   Knowledge Center supports viewing, supplementing, matching, binding and verification; it has no
   manual “新增知识需求” or generic create-requirement path.
2. **No Business Template.** Business creation and derivation produce an independent Business
   Draft with provenance. There is no Business Template, template marketplace, import-template or
   create-from-template flow.
3. **Evidence-based readiness.** Use Confirmed, Needs Confirmation, Missing Dependency, Conflict,
   Not Applicable, Ready and Design/Test/Production Ready based on facts. Test PASS alone is not
   Production Ready. Do not invent Business completion percentages.
4. **Business AI proposes global-resource use.** It may emit requirement, candidate and binding
   proposal. It cannot create global roles, data sources, Enterprise Capabilities, models,
   credentials, Service Identities, Knowledge Assets, plugins or channels.
5. **Role and policy separation.** Dynamic Business cannot create a Business Role. Business Role is
   enterprise-global; Business Permission Policy is Business-scoped. Similar names do not imply
   assignment or permission, and batch binding is additive with per-item results.
6. **Capability provenance.** The visible chain is Enterprise Capability -> Business binding ->
   Published Business Capability -> Agent. Exact Business/version/dependency provenance is visible.
7. **Agent assembly boundary.** Agent Builder assembles Published Business Capability plus
   interaction Instructions, Extra Knowledge, Model Policy, channel/access/version. It cannot edit
   Business Workflow, Rule, Permission, Data/UI Schema, SLA, Trigger, enterprise binding or
   Business Status.
8. **Shared user facts.** Agent Portal, Conversation, Global My Work and Agent-scoped My Work are
   projections over shared Runtime Task and Business Instance facts. Interaction Schema drives
   summary, fields, attachments, confirmations, actions, timeline and result/error states.
9. **Typed states.** Business Status, Workflow State, Task Status and Integration Status remain
   distinct. Conversation summaries do not become Business Facts.
10. **Stable identity.** Platform User remains the durable subject. Phone, name, IdP `sub` and
    external directory identifiers are bindings/attributes. Conflict fails closed. Service
    Identity cannot replace the actor of a Human Task.
11. **Authorization boundaries.** Platform Role controls the Control Plane; Business Role and
    Business Permission Policy control runtime actions. An administrator is not automatically an
    approver. Public commands recheck current authorization; a hidden button is not authorization.
12. **Conversation API separation.** Conversation API and Business Capability API are different
    contracts. Web, H5, WeCom and Feishu consume shared interaction semantics with trusted identity.
13. **Immutable release chain.** Immutable Agent Version -> Deployment -> Channel Binding in one
    environment; publishing routes the same exact version, with no environment selector or
    promotion step. Rollback changes routing only; existing facts and
    instance Business Version remain.
14. **Examples are not product modules.** Procurement, work order/ticket and contract data are
    fixtures and acceptance scenarios. They are not core modules, Business Templates or implicit
    joins across unrelated example records.

## Command and evidence rules

- A sent request is not success. Success includes affected object ID, revision/version and applied
  changes; batch results are itemized.
- Formal changes bind an object and revision. Conflict preserves the draft and exposes base/latest
  differences; there is no silent last-write-wins.
- External unknown/timeout becomes Pending Verification. Query/reconcile before retrying a write.
- Callbacks require source/signature evidence, event ID, version and instance association,
  deduplication and out-of-order isolation.
- Upload, parsing, indexing or retrieval hit does not verify a Knowledge Requirement. Binding an
  exact published Knowledge Asset version requires coverage, validity and access evidence.
- Claimed model capability and verified model capability are visibly distinct. Platform, Agent and
  Deployment policy combine by tightening; Data Egress Policy cannot be loosened below platform
  requirements.
- Imported user/organization data displays source authority, mapping and conflicts before apply.
  External deletion disables rather than erases historical actors/facts.
- Audit viewing and export are separately authorized. Export is scoped, reasoned and audited;
  masked data stays masked.

## Approved navigation consolidation — CR-PLATFORM-SIMPLIFY-001 (2026-11-06)

The approved second-level entries in `UI_BASELINE.md` “Navigation and actions” replace the prior
formal sidebar/tab entries for those areas. Hidden entries keep their routes and contextual links;
no data, route or permission is removed. The identity-mapping page moves into People detail (A2).

## Approved primary entry — 问数 (CR-PLATFORM-RESHAPE-001 R1; Stage E1 decision 2026-12-02)

“问数” is an approved primary navigation entry between 业务中心 and 智能体中心 (second level: 数据集).
It adds no permission beyond the dataset resource actions recorded in the Stage E1 design.

## Forbidden drift

- No manual “新增知识需求”.
- No old Business Template vocabulary or template entry.
- No arbitrary raw provider/capability in Agent Builder.
- No edit controls for Workflow/Rule/Permission/Schema/SLA/Trigger inside Agent Builder.
- No generic enabled/disabled switch standing in for typed lifecycle states.
- No unsupported user/organization API console or developer scenario selector in formal product
  navigation.
- No invented global Plugin Registry, Asset Registry or Policy Center sidebar entry when the formal
  design places that view in context.
- No unconditional approve/reject/return/retry in read-only or terminal Runtime states.
- No generic catch-all route claimed as Figma coverage.
- No desktop shell shrunk into H5 and no invented mobile navigation.

## Formal action discipline

Every primary CTA, tab, menu and submenu must have a formal board/spec or P0 rule. A generic editor
does not authorize create, publish or delete controls across modules. Knowledge library/document,
FAQ or web-source creation remains available where formally designed; the generated-only rule
applies specifically to Knowledge Requirement.

## Approved exception and F9 evidence

D01 may replace undefined Business percentage progress with actual fact/readiness states while
preserving the formal layout. It cannot convert example percentages into invented statuses and
does not authorize changes to other boards.

Maintain `tools/frontend-f9-antidrift.mjs` and its negative fixture as supporting production UI
drift evidence. UI changes run the focused public-contract/browser guard plus the repository's
normal frontend validation. A source scan alone is not acceptance.

CR-S2-001 A1+A2 (approved 2026-09-22) permits `冻结用于测试` and an explicitly Frozen result
inside the existing Business Designer version/readiness context, using its existing layout and
components. This is a P0 extension, not an existing Figma action. It adds no page/navigation and
does not modify Figma. Preserve B12/B15 publication meanings and Mock publication behavior;
real freezing cannot display publication success or create Published Business Capabilities.

CR-S6-ANALYST-AUTONOMY-A5-UI U1+U2 (approved 2026-10-28 by the request to complete K03)
permits two existing-context TEST actions and no new page, route, sidebar or Figma edit.
Beside the Frozen result, `部署到测试环境` posts one workflow deployment for that exact Frozen
version, checks matching Draft readiness and reads back command/deployment state; pending and
unknown results retain their intent across reopening and are not posted again.
Inside the existing Business Role detail, `编辑业务能力权限` adds one `business_capability`
query or action rule and resubmits the role's saved policy set. Display current policies,
base/latest conflicts and per-rule outcomes; unknown writes permit only read-only verification.
The owning UI baseline records the complete interaction boundary. Neither control grants
authority by being visible, and neither uses the words 发布 or Production Ready.

CR-S4-002 A1+A2 (approved 2026-09-23) allows only the existing I02/I04/I07 dialogs to collect
explicit mandatory reviewed Binding inputs using their current Save/Cancel flow. Keep detailed
contract authoring through existing typed APIs where boards define no editor/action. No new route,
sidebar, secret value, arbitrary SQL, implicit grant or network permit. Preserve saved IDs/revisions
and partial receipts; unknown writes are not automatically repeated. See the owning UI baseline
and `docs/tasks/CR-S4-002-integration-configuration-ui.md`; this does not authorize Figma-file edits.

## K01 bounded chooser exception

CR-BC-B04 first batch (Human-approved 2026-10-23) permits only Model/Egress selection for confirmed
requirements in the existing B03 dependency area. Reuse search/radio/explicit confirmation and original
server gates; show exact source/revision with no preselection, resource creation or automatic binding.
No route/menu/Figma change, adjacent policy editor or other resource expansion. Preserve unknown-write,
identity, revision and renewal behavior; implementation/browser/Human evidence remain separately required.


## K01 manual identity-binding exception — 2026-11-01

Human approved [CR-K01-MANUAL-BINDING-UI](../tasks/CR-K01-MANUAL-BINDING-UI-20261101.md):
within the existing Human mapping context, allow explicit operator-reviewed binding through the
existing issuer/subject POST. This is distinct from the unimplemented machine-trusted O11 feed.
Use enabled Human/provider, read-only issuer/target, exact subject and explicit confirmation.
Keep server authority, uniqueness and no-merge rules; no generic provider/binding CRUD, new
navigation, permissions or credential handling. Unknown locks survive reopening and permit
only exact authorized GET verification, never an inferred failure or POST replay. The owning
UI baseline and CR define the complete bounded exception and required browser/Human checks.


## K01 R/U/N exception — 2026-11-02

The Human-approved [R/U/N supplement](../tasks/CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-20261102.md)
supersedes only K03's capability-only Business Role input boundary and adds the existing-node role
scope chooser. U uses the finite existing TEST actions/scopes with exact Business/version and
complete-set preservation. N edits only existing scope role_ids, plus the required workflow artifact
revision metadata through the existing typed proposal; full server diff and separate confirmation
remain mandatory. No new navigation, Figma board, backend contract, implicit grant, scope/action
creation or Analyst request follows. Unknown writes stay locked and current actor/authority/version
checks remain. The owning UI baseline and CR specify limits; approval is not browser or visual PASS.

The approved [distinct-person transfer supplement](../tasks/CR-K01-DISTINCT-TRANSFER-20261103.md)
also permits the existing transfer action with self-owned scope in this editor, retaining its
current-catalog intersection and exact TEST Business/version. All other finite input limits remain.

## Same-request knowledge verification exception — 2026-11-03

[Retained-window CR C](../tasks/CR-RAGFLOW-RC2-RETAINED-WINDOW-20261103.md) explicitly permits
`继续原核验` only for a fully retained VerifyProcess body and key in the existing pending area.
Read the original receipt first; only structured 404 plus current same actor/source/generation
allows an explicit same-body POST. Unknown and permission errors remain locked. No other command,
new key, automatic retry, new route or Figma edit is covered. See the owning UI baseline and
`contracts/content-live-http.v2.md` for the full boundary.
