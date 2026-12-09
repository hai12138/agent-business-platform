# UI and Figma Baseline

## Single environment — CR-SINGLE-ENVIRONMENT (approved 2026-12-09)

[CR-SINGLE-ENVIRONMENT](../tasks/CR-SINGLE-ENVIRONMENT-20261209.md) makes the platform single-environment. The only environment value is
`TEST`; it is kept unchanged in stored records, hashes and contracts, and `PROD` can no longer be
created (validation and migration 0149). In this document, "TEST" means that single environment;
statements about PROD, TEST-to-PROD promotion and separately qualified per-environment bindings
are superseded. Pre-release test runs (test entry, test audience, routing evaluation, admin test
instances, candidate tests) are retained and are not an environment. The authorization scope
string `PLATFORM_AUTHORIZATION_ENVIRONMENT` is a separate concept and is unchanged.

## Approved Business policy surface — K01-BPP P4, 2026-10-23

[CR-K01-BPP-001 A–F](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md) extends only
B03 Designer's existing dependency area with contextual policy management and capability selection.
This separately approved exception extends the earlier Model/Egress-only chooser boundary below.
Reuse the existing route, three-column layout, dialogs and controls; no global Policy Center,
new navigation, Figma-file edit or Business permission editor in Agent Builder. This is approved
scope, not implemented UI, a generated API client or visual acceptance. Exact data/command rules:
[policy management v1](../../contracts/business-permission-policy.v1.md).

| Surface / action | Required boundary and truthful result |
| --- | --- |
| Management list / detail / history | Current Human TEST management read plus Business read; stable ID, selected exact version, current head/version and enabled state distinguished; history read-only |
| Create definition | Same read gates plus management create and Business update; closed form saves disabled v1, never auto-enables |
| Revise definition | Same read gates plus management update and Business update; new immutable version, head etag checked, enabled state preserved; no edit-in-place history |
| Enable / disable | Same read gates plus the exact management enable/disable and Business update; explicit impact confirmation, expected etag and confirmed=true; no implicit toggle on save |
| Select for capability | Current enabled version of this Business, readable eligible Role dependencies, explicit unselected choice; original proposal/confirm permissions remain; no automatic binding/grant |

Buttons reflect current availability, but every request still checks server authority. Business
creation, installation-admin, menu or development access cannot imply any of the five new actions.
Unauthorized rows/names/counts remain hidden. Lists/versions/impact follow the contract's visible-row
pagination and next_offset/null termination; no hidden total or assumption that one page is complete.
Impact lists only currently readable Frozen/Published references, and always warns that enable/disable
affects all definition versions, including references not shown. Zero visible rows does not mean no
impact. Show the exact definition version/current state and submit the read head etag on confirmation;
a concurrent change rejects.

The form uses a name, existing exact Business Role choices, Query/Action, an existing workflow
operation for Action, one of the six V1 scopes and bounded explicit resource IDs only when required.
No raw grant JSON, SQL, expressions, Role creation or user assignments. Separate labels/actions for
saving a definition, enabling it, proposing capability binding and confirming that proposal. A saved
policy or metadata requirement binding never displays “execution permission configured”. Policies
are constraints; actual exact-version grants and S3 authority remain independently administered.

The chooser presents exact policy/version and current eligibility, without default selection.
Only v4/v5 capability authorization is in scope, exclusive with inline requirements; stale Draft
selection requires explicit reselection/proposal/confirmation. Show any replacement of inline/ref
in the proposal diff. Top-level/node policy consumption and v5 qualification remain blocked.
Cancellation before submit writes nothing. Saving, binding and freezing must not be labelled TEST
success, Published or Agent-enabled; subsequent runtime checks may still deny execution.

Loading, empty, denied, readonly history, disabled, stale and unknown outcomes are distinct. Preserve
ordinary inputs on same-Human renewal and 409; reread latest state before a new explicit decision,
never auto-resubmit. Stable per-command keys, disabled duplicate submit and exact receipt readback
handle double-click/uncertain replies. Unknown retains its original key and write lock: only receipt/
current-state reads, never a new key or write retry. An absent receipt is not proof of failure;
revoked readback stays unresolved. Identity/Business changes clear old state and ignore late replies.
Keep input only in the existing transient page state, not persistent storage. Modal focus containment,
restore-to-trigger, safe initial focus, keyboard operation and readable wrapped IDs on narrow screens
need later production-App browser evidence; synthetic transport and Human visual approval stay separate.

Approved [CR-DEMO-17-ANALYST-QUESTIONS-001](../tasks/CR-DEMO-17-ANALYST-QUESTIONS-001.md)
permits an inline question card in B02's existing conversation column: provider suggestions,
editable custom answer, previous/next, answer summary/revision and one explicit set submission.
Preserve the three-column composition, ordinary composer, ownership and original submission locks.
No answer is preselected; navigation never calls the model. Same-Human renewal retains local answers,
identity changes clear them, and accepted old sets cannot be submitted again. Answering never confirms
a Business Proposal. No route/menu/Figma-file change. Exact compatibility and input boundaries are
in `contracts/business-analyst-questions.v1.md`; approval is not implementation or visual evidence.

Approved [CR-DEMO-15-SILENT-RENEWAL-001](../tasks/CR-DEMO-15-SILENT-RENEWAL-001.md) keeps the current
page, ordinary inputs, focus/selection and open forms during verified same-Human credential renewal.
Natural expiry without usable renewal shows a bounded in-page Alert/Button notice instead of automatic
navigation. Ordinary unsubmitted input remains available for explicit handling; protected operations
stop and secret fields clear. Explicit logout, account/subject replacement and cross-tab logout still
clear old content. Reauthentication navigation requires Human action after the unsaved-input notice;
there is no cross-document draft persistence. No new route, menu, Business action or Figma-file change.
Approval is not implementation or visual evidence.

Approved [CR-DEMO-14-ACCOUNT-LABEL-001](../tasks/CR-DEMO-14-ACCOUNT-LABEL-001.md) replaces UUID-only
Human labels with the authorized login username in existing user, role and runtime surfaces.
Retain stable IDs as secondary information and every route, selection value and command key;
unavailable labels remain honest, Service identities stay distinct, eligible sets never expand.
No profile/contact read, new page, navigation, CTA or Figma-file change is authorized. Session
changes clear pending/displayed labels. This is approved scope, not implementation or visual evidence.

The approved owner-only saved-Key exception displays the complete current Key when its
configuration editor opens. The read-only display and blank replacement input are separate;
closing the editor clears browser display state without deleting the encrypted server Key.
Current-session, model, revision, generation and dirty-input guards apply. The exception
adds no route or navigation. See `contracts/model-key-reveal.v1.md`.

Approved CR-S6-MODEL-FORM-002 replaces the separate model credential/probe panel with
the existing create/edit form: optional password, save, visible bounded test conditions,
and one explicit test button. Default technical call settings are created automatically
and editable under a collapsed advanced section. No route/sidebar/Figma-file change.
Current exact eligibility and actual Key storage mode/lifetime must remain visible.
CR-S6-MODEL-PERSISTENT-KEY-003 permits a same-form test action that first saves dirty/new
configuration and reads conditions, then requires a distinct explicit click after showing
target and fee. Missing conditions remain actionable with readable blockers. Encrypted
storage has no default expiry; legacy temporary mode stays labeled. Explicit confirmed
Key revocation/deletion remains in the same form, with backup-retention disclosure.

## Formal source

- Figma file key: `P3nNWP4bZcvk4AezStR52E`.
- Formal product scope: groups 10–85, **36 formal page groups / 169 formal product boards**.
- Formal boards are the visual, layout and page-structure source of truth after P0 baseline/ADRs.
- Supporting H01–H18 rules and shared component variants apply where the formal board references
  them. Snapshot/archive pages are not implementation sources.
- A board may be a dialog or state within a route. Board count is not route count.

The maintained implementation evidence is:

- `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`
- `docs/frontend/FIGMA_ROUTE_COVERAGE.md`
- `docs/frontend/F9-CONFORMANCE-AUDIT.md`
- `docs/frontend/F9-FINAL-ACCEPTANCE.md`
- `docs/frontend/FROZEN-UI-RULES.md`

## Authority and drift handling

Use the repository Source-of-Truth order from `docs/baseline/README.md`. Figma does not override a
frozen product/domain invariant. Contracts do not authorize invented UI. Current code and fixtures
do not redefine either.

When a formal board materially conflicts with P0, stop and create a `CONFLICT REPORT`. Do not
silently choose a source or modify Figma. The approved D01 exception is already resolved: replace
undefined Business percentage bars with actual fact/readiness states while preserving the formal
surrounding layout.

CR-S4-002 A1+A2 (approved 2026-09-23) permits a compact governed-configuration section in existing
I02/I04/I07 dialogs: explicit reviewed REST addresses/endpoint/method, PostgreSQL username and exact
relation/column allowlist, and existing callback Service Identity/signing-credential references.
Reuse the existing layout/components and Save/Cancel actions; no page/navigation/Figma-file change.
Fixed platform callback/protocol values remain read-only. No raw secret, inferred admission, grant,
automatic Review/Test/Publish or Business Binding. Operator network permits remain server-owned.
Exact scope, partial-receipt, test and rollback rules: `docs/tasks/CR-S4-002-integration-configuration-ui.md`.

## Navigation and actions

CR-PLATFORM-SIMPLIFY-001 A1 (approved 2026-11-06) defines the current second-level entries and
supersedes the corresponding formal-board navigation: Resource Center = Knowledge (retrieval test,
knowledge requirements) / Data Sources (capabilities and contracts, event intake) / API; Testing =
Business test / Regression; Release and Runtime = Release management / Runtime monitoring; Organization
and Security = People / Organizations / Business Roles / Audit; Settings = Model configuration.
Platform Roles, identity mapping, identity providers, asset catalog, dependency impact and policy
center are not navigation entries; their routes remain directly reachable and contextual links stay.

CR-PLATFORM-RESHAPE-001 R1 (approved 2026-11-24) retains a “问数” (Data Q&A) menu; Stage E1 user
decision 4 (2026-12-02, `docs/tasks/STAGE-E1-DESIGN-20261202.md`) places it as a primary entry between
业务中心 and 智能体中心, with the second-level entries 数据集 (`/data-qa/datasets`) and 问数模型
(`/data-qa/models`, Stage E3, `docs/tasks/STAGE-E3-DESIGN-20261203.md`) and 探索
(`/data-qa/explore`, Stage E5, `docs/tasks/STAGE-E5-DESIGN-20261204.md`, user decisions 2026-12-04).
Primary navigation
therefore has nine destinations in that order.

- Every visible primary CTA, tab, menu item and submenu maps to a formal board/spec or an approved
  P0 rule.
- Do not add a CTA, menu, route or Business entry because it seems useful or because a generic CRUD
  pattern exists elsewhere.
- Resource inspection boards may remain contextual; they do not automatically become global
  sidebar sections.
- State variants, dialogs and pattern sheets do not automatically become routes.
- Unknown routes and unknown detail tabs fail explicitly; a catch-all record editor is not formal
  coverage.

## Product surfaces

### Administration

One generic Business Operations Center covers dashboard, Business modeling, Agent assembly,
resources, test/evaluation, release/runtime, organization/security and system policy. Dynamic
Businesses use schemas and projections rather than generated per-Business applications.

### User side

Agent Portal, Conversation, Global My Work and Agent-scoped My Work share Business Instance and
Runtime Task facts. Web and H5 implement the same Interaction Schema and Conversation semantics;
H5 uses its formal mobile composition rather than a scaled desktop administration page.

WeCom and Feishu are adapters to the same channel-neutral interaction contract. A channel cannot
widen permission, bypass confirmation or invent actions.

## Visual and interaction rules

- Preserve formal per-board information architecture and hierarchy before polishing local detail.
- Reference viewports 1586×992, 1448×1086 and H5 430×932 are composition targets, not whole-page
  scale factors.
- Reference shell dimensions are a 194px global sidebar, 56px top bar and 20px content margins
  where specified by the formal boards; detail navigation uses formal top tabs.
- Brand color `#0066CC` is the approved product override. Other tokens follow verified Figma values
  unless accessibility requires a recorded narrow adjustment.
- Loading, empty, error, disabled, read-only, denied, stale revision, pending verification and
  terminal states remain distinct.
- H5 primary touch controls target 44px. Do not invent a mobile bottom bar from desktop navigation.
- Dialogs contain focus, avoid dangerous initial focus, apply risk-appropriate Escape behavior and
  restore focus to the trigger.
- Reduced-motion behavior is preserved. Figma motion is inspected before implementation; no new
  animation dependency is inferred.
- Browser screenshots plus keyboard/interaction checks are required for visual acceptance. Source
  inspection alone is not evidence of implemented conformance.

## Current acceptance boundary

F9 completed the authorized frontend Mock/Hybrid correction at commit `7f119af` with
`PASS_WITH_LIMITATIONS`: all 36 groups / 169 boards are mapped, 17 required representative surfaces
are `PASS_WITH_MINOR_DIFFERENCE`, and no known HIGH/MEDIUM residual remains. This does not claim 169
pixel-identical screens, production authorization, real external integration or completed Backend
contracts.

F9 anti-drift tests and the detailed board map remain supporting evidence. P0 consolidates their
rules; it does not change frontend behavior or Figma.

## Approved K01 resource binding — 2026-10-23

[CR-BC-B04 first batch](../tasks/CR-BC-B04-modeling-resource-catalog-20261015.md) permits a bounded
existing-resource chooser in B03 Designer's dependency area for confirmed Model/Egress requirements.
Show current binding ID/revision and authorized candidates; search, unselected radio choices and an
explicit confirm use existing resource/binding routes. No creation, default choice or automatic binding.
Preserve layout, routes, navigation and other resource flows. Current authority/revision, denied/empty/
stale states, unknown-write locks and identity/Business late-response isolation remain; same-Human
renewal preserves local selection. This is an approved UI exception, not Figma edit or visual acceptance.

## Approved K03 TEST authoring controls — 2026-10-28

[CR-S6-ANALYST-AUTONOMY-A5-UI U1+U2](../tasks/CR-S6-ANALYST-AUTONOMY-A5-UI.md)
permits the existing Frozen-result deployment action and Business Role policy section. The Human
explicitly authorized completing these interactions and their regression/browser qualification.
No new route, navigation, Figma board, permission action or public contract is introduced.

The Frozen result binds the exact Business/version and displays the current executable check only
when its Draft revision matches; otherwise deploy-time compilation of that Frozen version decides.
One TEST request retains its intent; pending/dispatching/unknown states recover through authorized
command/deployment reads, never automatic POST replay. Missing command identity stays unresolved,
not presumed failed or safe to resend. The deployment hint uses the existing Business selector.

Business Role detail lists current BUSINESS policies. The bounded query/action editor preserves
other rules, binds the observed policy version, retains draft/base/latest on conflict and requires
an explicit new baseline selection. Saved results are itemized. Unknown writes stay locked until
read-only evidence verifies the exact next revision and submitted rules; later revisions do not
prove the original outcome. Identity changes isolate results; same-Human renewal preserves intent.
Browser, keyboard and screenshot evidence remains separate from Human visual approval.


## Approved knowledge report confirmation — 2026-11-01

[CR-RAGFLOW-RC2 G1–G3](../tasks/CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md) extends
the existing knowledge panel with exact preapproved budget terms and one owner command
consent, a validation report summary and individual Business requirement/source-quote
confirmations. No new navigation, Figma edit, automatic confirmation or browser-issued
validation. Preserve current identity/revision boundaries, original receipt recovery and
unknown write locks. Show source quotes literally with hashes/byte ranges; distinguish
automated source fidelity from the Human’s coverage decision. Publication must name the
reviewed report ID/digest and confirmed quote references. Later activation, browser checks
and Human visual approval remain separately observed evidence.

The same panel exposes the original processing lifecycle: read exact source-processing
budget terms, explicitly confirm one `process` command, then explicitly `verify_process`.
A known parse acknowledgement is pending verification, not completed indexing. An unknown
write permits only its original receipt reads; explicit verification is offered only after
a known processing acknowledgement and current server capability. No new processing state
machine or implicit model call is introduced.


[Approved H](../tasks/CR-RAGFLOW-RC2-MARKDOWN-SOURCE-MAPPING-H-20261101.md) adds a per-source
label to the same report: “原字节验证” for unchanged exact extraction, “映射验证” for the named
bounded Markdown mapping. Mapped sources show original/extracted byte counts and explain that
only verified structural line breaks were omitted. Original quotes retain their own byte positions;
no global exactness claim covers a mixed-source report. The mapping digest is available with
source evidence. Requirement coverage still requires a separate explicit Human decision.
This does not create a new route, navigation, automatic confirmation or live qualification claim.


## Approved manual Human identity binding — 2026-11-01

[CR-K01-MANUAL-BINDING-UI](../tasks/CR-K01-MANUAL-BINDING-UI-20261101.md) is approved for
the existing Human identity-mapping context. This narrow exception permits an explicitly labelled
operator-reviewed issuer/subject binding through the existing public POST. It does not claim
O11's machine-verified candidate feed is implemented. Use only a currently readable enabled
Human and registered enabled provider; provider/issuer and target Human remain visible and
read-only during confirmation. The operator supplies the exact subject read from the trusted
identity management page, never a name/phone/username-derived match.

Submit only the existing issuer/subject body after a distinct confirmation; server permission,
Human type, provider eligibility, uniqueness and privileged-binding protections remain. No new
route/navigation, provider creation, Service Identity, force merge, unbind, credential input or
automatic grant. Provider directory stays read-only. Do not mount the unsupported API console.

Unknown submission retains its tuple and write lock across closing/reopening. Only authorized
GET readback may verify a unique exact matching binding, labelled as matching current state
rather than proof the original POST succeeded. Empty/filtered/denied/failed reads do not unlock
resubmission. Double-click submits once; subject/identity changes isolate old results and late
replies, while same-Human renewal preserves ordinary unsubmitted inputs. Ordinary drafts remain
in memory. The existing minimal pending-recovery pattern may persist only the stable verified
actor Human ID, target Human ID, provider ID, issuer and exact subject before submission; it
contains no password, bearer or ordinary draft. Corrupt or unavailable recovery storage refuses
the write. Pending records remain isolated by actor and target; an unknown lock clears only
after an exact verified result. A definitive POST rejection is distinct from an unknown result.
Preserve modal keyboard/focus and narrow-screen wrapping; product browser and Human visual
evidence remain separate from implementation and pure tests. Figma files and historical O11 evidence
are unchanged.


## Approved K01 isolated-role editors — 2026-11-02

[CR-K01 R/U/N](../tasks/CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-20261102.md) extends only two
existing contexts. Business Role detail may add the finite existing capability, instance and
Human Task actions/scopes named in U, always TEST and exact Business/version; retain the complete
old rule set, explicit denies, version conflicts, separate confirmation and unknown-result locks.
This supersedes K03's capability-only input limit, not its authority or recovery requirements.

The approved [distinct-person transfer supplement](../tasks/CR-K01-DISTINCT-TRANSFER-20261103.md)
adds only the existing `human_task/transfer` with `self_owned` to that same finite editor.
It requires a current Business catalog entry, exact TEST Business/version and separate full-set
confirmation. It does not grant membership, advance a task or change any backend permission.

The existing human-task node editor may explicitly select current readable role IDs for existing
assignment/target scopes through the typed runtime-definition proposal. Other runtime fields
remain unchanged. The same proposal declares the next workflow artifact revision using the
existing set_workflow operation with all other workflow fields preserved. The server validates
the full artifact and current authority; its full diff requires independent Human confirmation
before a new Draft revision. No Analyst call, inferred binding-to-runtime authority, new route,
Figma edit, public API, permission catalog or schema change is authorized. R uses three dedicated
empty roles and preserves all prior role/member/policy/version/instance facts. Source, browser,
actual grants and Human visual acceptance remain separately evidenced.

## Existing knowledge VerifyProcess continuation — 2026-11-03

Human approved [retained-window CR C](../tasks/CR-RAGFLOW-RC2-RETAINED-WINDOW-20261103.md).
Within the existing knowledge pending-command area, `继续原核验` first reads the original receipt,
then only on exact HTTP 404 and unchanged actor/source/generation/current eligibility submits the
complete stored VerifyProcess request with its original key. Incomplete legacy metadata cannot be
inferred or silently unlocked. There is no automatic POST, process/retrieve/publish retry, new page,
navigation or Figma change. Server idempotency and current authority remain authoritative; failed
or unknown continuation retains the pending record. Browser and Human visual results are separate.


## Approved release center completion — 2026-11-04

Human approved [A–D](../tasks/CR-RELEASE-CENTER-COMPLETION-20261103.md) for a real release overview,
immutable candidate/preflight/deployment/receipt and routing lifecycle, separately governed
conversation channel configuration and shared runtime admission. Independent `agent_release`
read/capture/preflight/promote/rollback/pause/resume/disable and `conversation_channel_binding`
read/create/update/verify use current Human authority and target environment; no automatic grants.
One environment: the released immutable content is routed directly after pre-release test and preflight (CR-SINGLE-ENVIRONMENT).
Rollback changes future entry routing only; old conversations, tasks and facts remain pinned.
Reuse formal P01–P17 and existing top tabs; do not change Figma or substitute preview facts.
This supersedes the prior S7 reference-only implementation hold. Current-database SQL installation
and actual grants require their concrete review; actual PROD, external delivery and paid calls
remain excluded. Approval is not implementation, dependency admission or real integration evidence.
