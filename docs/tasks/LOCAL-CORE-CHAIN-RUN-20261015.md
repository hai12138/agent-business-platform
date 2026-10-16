# Local core Business chain run (manual acceptance environment)

Task: LOCAL-CORE-CHAIN-RUN-20261015. Branch for records: `codex/backend-closure-20261015`.
Operated code line: `codex/deepseek-connection-20261012` at `247a50f` (API release
`39836ab` plus the `247a50f` DSH Analyst validator; Web `4dd8cf9` retained).

## Human authorization (2026-10-15 chat)

1. The model Key was already entered; no call budget restriction. Cursor starts the local
   Flowable engine and monitors/records it.
2. TEST-deployment UI entry (B20) is deferred; run the chain locally first.
3. All permissions are at Cursor's disposal; Platform permissions are not restricted for now.
4. Run on the Analyst line `247a50f` with a private `.local` launcher that adds Flowable;
   merging the two lines (including the duplicate Key-reveal contract) is a later task.
5. Codex is idle; Cursor exclusively takes over the local API process.

## Scope and boundaries

- Platform permissions use the existing approved `--development-platform-access` composition
  ([contract](../../contracts/platform-development-access.v1.md) on the operated line).
  Authorization code is unchanged. PROD stays denied. Business Roles and assignments for this
  fictional TEST Business were created through the product UI so Human tasks could be claimed
  by the logged-in owner.
- Model spend: a new private constructor policy (12 h, CNY peak-ceiling tariff rechecked
  2026-10-15) with `analyst_budget_mode=meter_only`, probe ceilings of CNY 5 per call /
  CNY 200 total / 100 attempts. No automatic retry, replay or quota mutation.
- Analyst scope: `current_owner_test_businesses` for TEST Businesses created after the
  new policy time. The existing Key, owner and credential checks are unchanged.
- Flowable: `local_acceptance_manual_workflow` on `127.0.0.1:19446`, image
  `flowable/flowable-rest:8.0.0` pinned digest, credentials outside the repository.
- No migration, schema, contract, dependency, Figma or frontend change. Port 55433 and the
  Keycloak/platform containers are untouched. No secrets, DSNs or bodies in records.

## Stop condition

Stop at a failed hard gate, an unknown provider outcome, a product/contract conflict or chain
completion; report evidence and limitations.

## Result

**PASS_WITH_LIMITATIONS.** The local TEST create-and-run chain completed on Flowable: Analyst
proposals, Role bindings, freeze, TEST deploy, instance start, three Human tasks, instance
`workflow_state=completed`. A follow-up Analyst round declared one Query and one Action
Business Capability; both passed candidate tests and are published to TEST (enabled,
selectable for Agent assembly). Production release (发布业务版本) stays disabled:
`production_ready=false` because `production_evidence` is outside S2.

The Key did not need to be re-entered.

## Log

- 2026-10-15 14:24 CST: Flowable started (`STARTED_NOT_ACCEPTED` launcher status); engine
  `8.0.0` returned 200 with credentials, anonymous 401, no error log lines.
- Key metadata (read-only): both `deepseek-flash` registries hold encrypted material, not
  revoked; provider ledger 12/12/12, none unfinished.
- 2026-10-15 15:00 CST: new private policy `e31019c3` (expires 2026-10-16 02:59 CST, peak
  CNY tariff rechecked on the official page, DeepSeek address re-resolved unchanged).
  Listener-free preflight passed (`runtime_eligible`, `business-analyst-max/1`, zero calls).
- Old API PID 8795 stopped with no unfinished provider work. Later API PID 40503 served the
  chain via `.local/core-chain-20261015/serve_core.py` (`--development-platform-access`,
  workflow runtime on, DSH diagnostic overlay). Web PID 23072 retained
  (`tmp/web-release-1b16110/apps/web`). Direct and Web-proxied health 200; anonymous
  credential status 401.
- Human signed in; no substitute account was created.

### Modeling (fictional TEST Business)

- Business `7df3a7e3-889e-435e-8301-e72e398f1946`, name 虚构设备借用审批 20261015.
- Analyst conversation `d741273e-1ccd-45dc-9199-ad157f0bda72`, model
  `25ed537d-1f09-479d-8f40-b37b31d99bab`.
- Fields: device_type (choice), borrow_days (integer 1–90), purpose (text ≤500).
- Nodes: `start_event` → `submit_application` → `approve_request` → `gateway_approval` →
  `register_dispatch` / `end_rejected` → `end_issued`.
- Business Roles created in the UI and assigned to the signed-in Human
  (`fc3ba580-daed-46bb-aa23-47da8d49af98`): 申请员工（虚构） `13144cb4-…`, 部门主管（虚构）
  `c77c3c9b-…`, 设备管理员（虚构） `b7e71cb4-…`.
- Analyst rounds 1–4 produced a valid Draft with `role_need` and bindings. Round 2 unknown
  state was ended without retry of the provider call.
- Frozen Revision 6 (`df46946c-…`) failed TEST compile: `deployment_not_ready` /
  `source execution expressions prohibited` (BPMN `conditionExpression` on a sequenceFlow).
- Round 5 removed the expression and set `approve`/`reject` `target_node_id`. Frozen
  Revision 7 (`ca52ab2b-…`) failed: `pool requires explicit claim`.
- Round 6 kept `workflow.revision=3` while changing `runtime_definition`; provider receipt
  committed but the Turn stayed `generating` (`result_pending` / `workflow_revision_reused`).
  The Turn was cancelled; no automatic retry.
- Round 7 incremented `workflow.revision` to 4 and added `claim` (`actor=candidate`) on both
  pool tasks. Accepted Draft r8. Frozen Revision 8
  `9656a791-7fad-447b-8b5c-6ae8564c7af5` compiled (1661 bytes).

### TEST runtime on local Flowable

- Deploy command `7a4e6a28-…` → deployment `3e7a23e6-2539-4a1e-ae74-79e538eeed83`, state
  `succeeded`, engine deployment id and definition id present. Idempotency key
  `local-core-chain-20261015-deploy-r8`. Web has no deploy button (B20); the call reused the
  live page session.
- Start from `/testing` with source `admin_test`, fictional fields 笔记本电脑 / 7 /
  虚构测试：本地核心链路验证用. Instance `653e32c0-217c-4984-ab77-7604c261524b`,
  `integration_status=succeeded`, `workflow_state=running`.
- Human tasks completed in 我的待办 by the same signed-in Human:
  - `submit_application` `af215e3b-…` submit → completed, outcome `submitted`.
  - `approve_request` `8715f10b-…` claim then approve → completed, outcome `approved`.
  - `register_dispatch` `16b8e5a8-…` claim then complete → completed, outcome `issued`.
- Final instance: `workflow_state=completed`, `integration_status=succeeded`, revision 6.

### Business Capability candidate test and TEST publication

- Analyst round 8 (proposal `14e91937-…`, base r8) added two `CapabilityDeclarationV4` and
  bumped `workflow.revision` 4 → 5; a structural diff confirmed only `workflow.revision` and
  `capabilities` changed (runtime definition, requirements and bindings identical). Accepted
  Draft r9.
  - Query 查询设备借用申请 `3c1f7a2e-5b8d-4e6a-9f0c-1d2e3f4a5b6c`: no input/output fields,
    `sync`, scope `all`, role 申请员工（虚构） exact version.
  - Action 发起设备借用申请 `6e2a9b4c-7d1f-4c8e-a05b-2f3e4d5c6b7a`: the three fields as input,
    `async`, `workflow_operation=start`, scope `all`, same role.
- Frozen Revision 9 `f5b81a8b-aca3-436f-892f-0faf6fe787ba` (SHA-256 `febc8b80…`),
  `test_ready=true`, evidence `authoritative`.
- The three fictional Business Roles had no BUSINESS-domain policies, so capability
  authorization would deny. The Web has no Business Role policy editor; through the live page
  session, 申请员工（虚构） received exactly two `allow` policies on `business_capability`
  (`query`, `action`), scope `all`, environment `TEST`, bound to this Business and Version r9.
  Policy version 5 → 6. Authorization code unchanged.
- Query: candidate `91995c30-…` (mapping `instances`), test `7a0ce2e9-…` passed, TEST
  publication `272e8224-e3bd-4756-a1c7-82eee2b3e63a` revision 1.
- Action: r9 deployed (command `40b7e689-…`, deployment `1ad07fb1-2ae9-42ea-a3cf-324f3323cf7d`,
  idempotency key `local-core-chain-20261015-deploy-r9`). Candidate `a198e879-…` (mapping
  `start`), intent `f3435e50-…`, command `c9406730-…` succeeded and started instance
  `9f60326f-20c6-4611-97d9-33a711612800` (fictional 平板电脑 / 3, `admin_test`, left
  `running` at `submit_application`). Evidence test `2ec082e6-…` passed, TEST publication
  `1ec375e0-8ea2-400a-8307-8d3e946a5d0a` revision 1.

### Flowchart rendering fix (2026-10-15 follow-up)

- Symptom: the Designer 流程图 tab showed bpmn-js "no diagram to display". Analyst
  `bpmn_xml` carries process semantics only, without BPMNDI, so the editor had no geometry;
  the role projection and reminder append depend on the same geometry.
- Fix `b7bddfd` on `codex/backend-closure-20261015`: `apps/web/src/data/bpmn-layout.ts`
  derives a deterministic left-to-right layout only when diagram interchange is missing or
  incomplete (process XML preserved verbatim, no new dependency); used by the editor import,
  `projectBpmnXml` and `appendReminderXml`. The editor fit now clears the modeler palette.
  The local acceptance Vite server additionally allows only the pinned bpmn-js icon-font
  directory (previously 403, blank palette). Mirrored into `tmp/web-release-1b16110`.
- Validation: 8 new layout tests; bpmn-moddle 10.2.0 parses the generated XML with zero
  warnings; web lint, typecheck and build pass; full web suite 1879/1883 with the same 4
  pre-existing model-form failures as `HEAD` (`window is not defined`). Browser: all 7 nodes,
  6 flows and labels render; 角色泳道 projects the three Roles.

### Agent assembly (TEST)

- Platform Agent Runtime TEST parent policy draft `55a43ef3-07ab-44a3-b0b9-4dad17724c49`
  r1 and Agent policy draft `cfe59a44-1f48-489f-af63-39562a673dbb` r1 (fast/reasoning model
  `25ed537d…@10`, retry limit 0). Both are drafts: 未生效、不可运行.
- Agent 虚构设备借用助手 20261015 `2623d743-ef81-4c15-adce-1016f2c4f4bf`: Business r9 with
  both TEST publications, instructions, exact policy `cfe59a44…/1`. Frozen Agent Version
  revision 3 `8a1edcfd-b1e8-42c2-b630-3f8168d58407`. TEST entry configuration
  `3af4cbf6-5e2c-4306-a254-f0263985b3e4` r1 (signed-in Human, web/h5).
- Boundary: the operated API composes Agent runtime with `AgentTestModelPolicies(())`; no
  product `IntentProvider` exists (only the repository e2e marker `test_adapter`), and action
  delivery needs a separately configured forwarding Gateway. Agent TEST cannot pass as-is
  (resolved by CR-S6-AGENT-INTENT-REAL-001, next section).

### Agent intent with a real model (CR-S6-AGENT-INTENT-REAL-001)

- Code: `86dbf50` and `1720029` on `codex/agent-intent-real-provider-20261015` (see the CR).
  0073 applied to the local TEST database at 09:29:57Z.
- Operation: the old API (candidate `39836ab`) stopped with no claim in flight; a private
  launcher started the `86dbf50` candidate with an env-only launch, the real
  `agent-intent-classification/1` binding for Agent policy `cfe59a44…/1`, the Agent
  runtime-test, Query, Action and Turn workers (sequential, 1 s, items pending at startup
  ignored), a loopback-only callback listener and the pinned forwarding Gateway bundle on
  the official Node v24.13.0 darwin-arm64 runtime (SHASUMS256 verified; profile digest
  matches `PLATFORM_FORWARDING`). Preflight assembled everything with zero calls.
- Browser run (signed-in Human, fictional data):
  1. Agent TEST Query 「请帮我查询一下设备借用申请现在的状态」 passed — claim `9dcc683e…`,
     result `84bc3eba…`, evidence 真实模型单次意图分类（TEST）.
  2. TEST enabled — availability revision 1 referencing that result.
  3. Portal conversation `7cb86281…`: the Query message classified `single_match`; the
     selected Query ran through Gateway and returned the existing instance `9f60326f…`.
  4. The Start message classified `single_match` to 发起设备借用申请; the Human filled
     投影仪 / 3 days / a fictional purpose, generated the confirmation and confirmed; the
     receipt shows 当前回执已成功.
  5. Platform instance `3d589ff5-5455-4045-9d77-aea2af1e418e` (start command succeeded,
     integration succeeded) ↔ Flowable process instance `d2e61565…` (business key equals
     the platform instance, definition `platform_1ad07fb1…` v1).
  6. My Work shows task `26fbd377…` `submit_application`, 已分配, with the conversation
     values; Flowable holds the matching task `d2e6638b…` (engine assignee empty, the
     assignment is a platform fact).
  7. Continued in My Work by the same Human: submitted `26fbd377…` (submitted), claimed and
     approved pool task `d88ee11f…` 主管审批 (approved), claimed and completed pool task
     `7872ce0f…` 管理员登记发放 (issued). Timeline ends with 流程已完成; Flowable history
     shows the process ended at `end_issued`, all three tasks ended, no running execution.
- Real calls: 3 (TEST, Portal Query, Portal Start), each one attempt, ≈1.8 s, HTTP 200,
  receipt committed. Ledger 20 → 23 admission/claim/completion, no unfinished claim.
- Defect found and fixed: the Conversation read the Query receipt once right after
  preparing it; with asynchronous Gateway delivery the API answers 409
  `invocation_receipt_unavailable` and the UI showed 服务请求失败（409）. Fixed in `1720029`
  (bounded re-read of the same receipt) and mirrored into `tmp/web-release-1b16110`.
- Diagnostics (structure only, private, uncommitted): `.local/agent-intent-20261015/`
  `worker-events.jsonl`, startup records, and `.local/core-chain-20261015/provider-stages.jsonl`.

## Findings (not fixed in this run)

- Designer node configuration shows "尚无已发布业务能力" although the Business has two TEST
  publications.
- Agent model policy binding is only reachable through 交互与固定引用 (manual ID/version);
  the 模型策略 page saves a draft but cannot bind it.

- The Analyst has no Role catalog in context; valid non-applicant assignments needed
  explicit Role IDs in the prompt.
- The Analyst does not fill `role_need` when assignments already reference Roles, which
  blocks readiness until a dedicated round.
- The UI Role picker shows a timestamp instead of the Role description.
- TEST compile rejects BPMN `conditionExpression` children; gateway routes must be
  `outcome` + `target_node_id` on the upstream Human task. Pool tasks require an explicit
  `claim` with actor `candidate`. Changing `runtime_definition` without bumping
  `workflow.revision` is `workflow_revision_reused`.
- Web has no deploy action (B20). Frozen Versions with no Query/Action Capability cannot
  run candidate test or publish.
- The Web has no editor for Business Role policies, so `business_capability` grants needed a
  direct API call; Capability candidate tests are unreachable from the UI alone.
- The Analyst does not propose Capability declarations unprompted and has no Role version
  catalog; exact Role versions had to be supplied from the frozen dependencies.
- The Web Query mapping accepts only declarations without input fields, and Action
  declarations without output fields.
- The freeze confirmation dialog stays open after navigating to the Capability page and
  blocks clicks until closed.
- After a passed provider receipt, a Turn can remain `generating` (`result_pending`) when
  `propose` raises a ModelingError other than `invalid_proposal`; the UI then requires a
  Human cancel before a new round.
- Structure-only diagnostics: `.local/core-chain-20261015/analyst-diagnostics.jsonl` and
  `provider-stages.jsonl`. Private helpers stay mode 0600 and uncommitted.

- The operated API has no product composition for the Agent workers or the Gateway; this
  run used a private launcher. A product launcher/worker process is still missing.
- The pinned Gateway has win32 and linux bundles only; on macOS the win32 bundle ran on the
  pinned Node version. The Web toolchain used the local Node v24.21.

## Next ready

- Agent conversation chain complete for local TEST through process end (`3d589ff5…`);
  optional: finish or leave the Action-test instance `9f60326f-…`.
- Analyst autonomy: suite + PROPOSED CR in
  [`ANALYST-AUTONOMY-BASELINE-20261015`](ANALYST-AUTONOMY-BASELINE-20261015.md) and
  [`CR-S6-ANALYST-AUTONOMY-001`](CR-S6-ANALYST-AUTONOMY-001.md); Wave-1 real-model
  baseline awaits Human re-login after the 2026-10-16 admission renewal/API restart.
- Merge `codex/agent-intent-real-provider-20261015` and `codex/deepseek-connection-20261012`
  with this line as a separately authorized task.
- Merge the two code lines (duplicate Key-reveal contract) as a later authorized task.
- Do not treat this TEST run as Production Ready.
