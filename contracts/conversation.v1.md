# Owner-bound Conversation — v1

L08 adds [current release route opening and original-key recovery](release-center.v1.md#current-route-conversation-opening--l08-local-continuation).
It retains this Conversation schema, Human ownership, immutable source and all existing operation APIs.

Authority: S5 and approved CR-S5-001 A1+A2. Conversation is interaction history, not Business
Facts, a task store, an implicit permission, runtime availability or a successful test receipt.

## Owner, exact version and current admission

A Conversation has a platform stable ID, one immutable Human owner, one exact Agent ID/Version/hash,
one runtime configuration, Web/H5 channel, immutable creation request/key/hash and separate lifecycle
revision. Its creation-time entry revision/digest references retained policy history for audit only.
Every create/retry/read/list/history/archive checks the current enabled Human and current Agent entry.
Policy narrowing or role revocation takes effect on the next request, including historical reads.
There is no administrator read-all, delegated owner or Service-as-Human path. Listing filters by owner
in persistence, then current entry, and returns no unfiltered total. An Agent edit/version never
migrates an existing Conversation. Unknown source associations fail closed.

Runtime creation requires evidence-backed current availability. Explicit candidate-test creation
instead requires independent agent_test_runtime/test on the stored exact Agent Version and the
same current Human/selector/audience/channel intersection. It is a distinct administrative TEST
operation, not fallback from a denied runtime request, an automatic enable or a Business grant.
The stored mode is immutable; a candidate conversation cannot be relabeled runtime by a later write.
Candidate mode is reauthorized for every request and does not waive capability/S3/S4 dispatch checks.

Same owner/key and same request returns the same conversation only after current entry checks;
changed request or mode conflicts. Archive accepts the current expected revision, changes active
to archived, removes it from active listing and retains its identity/version/history. It never
deletes or compensates a Business Instance, Task, command or external effect. Retention/erasure
and shared conversations remain outside S5. Archived history still needs current owner/entry.

## HTTP

The existing verified Human boundary resolves the actor. Closed bodies reject owner/actor IDs,
mode, Agent hash/version nomination, prompt role, passed/enabled and authority fields.

| Method/path | Closed input | Admission |
| --- | --- | --- |
| POST /v1/conversations | configuration_id, channel, title, idempotency_key | current runtime entry |
| POST /v1/agent-test-conversations | same ConversationRequest | explicit current TEST action + entry policy |
| GET /v1/conversations | include_archived, bounded limit/offset | owner + per-row current entry |
| GET /v1/conversations/{id} | None | owner + current entry for stored mode |
| GET /v1/conversations/{id}/revisions | None | owner + current entry for stored mode |
| POST /v1/conversations/{id}/archive | expected_revision | owner + current entry for stored mode |

401 unauthenticated; 403 denied; 404 absent; 409 conflict; 422 malformed; 503 unconfigured.
Creating history does not execute a model, DSH tool or Business capability. There is no HTTP worker
bypass or caller assertion of a successful test. New requests cannot nominate privileged message roles.

## Messages and Turns

Sending one nonblank bounded text message creates one immutable `user` Message and one accepted
Turn atomically with its revision and Outbox event. Actor, Conversation/Agent references and message
provenance are server-resolved. An assertion of approval inside text remains untrusted text; it is
not a confirmation, tool call or Business command. The input hash binds text, idempotency key and
expected Conversation revision. Within that Conversation, matching retries return the same Turn;
changed input conflicts. Current owner/entry, active Conversation and expected revision are checked
before either accepting a new message or returning an existing retry.

| Method/path | Closed input | Output |
| --- | --- | --- |
| POST /v1/conversations/{id}/messages | expected_conversation_revision, idempotency_key, text | accepted Turn |
| GET /v1/conversations/{id}/messages | bounded limit/offset | ordered owner-visible messages |
| GET /v1/conversations/{id}/turns/{turn_id} | None | exact associated Turn |
| GET /v1/conversations/{id}/turns/{turn_id}/interaction | None | retained response and selected current projections |
| POST /v1/conversations/{id}/turns/{turn_id}/cancel | expected_revision | retained cancelled Turn |

Every read/cancel rechecks the current enabled owner and stored-mode entry. A turn from a different
Conversation rejects even if both Conversations have the same owner. Archive prevents sending but
does not erase messages. Cancellation accepts an accepted Turn or a routing attempt still awaiting
model completion, with exact current revision. A cancellation that wins during model latency retains
the user message and claim, prevents an assistant response, and never cancels an S3/S4 command or
compensates an effect. Gateway/command cancellation remains a separately governed execution operation.
There is no client-supplied assistant/system/tool role, result, confirmation or successful outcome.

## Context construction

ContextBuilder is a trusted, pure application seam; provenance is not authorization evidence.
It accepts one exact verified Agent Version and the application's already-authorized subset of
exact assembled capabilities. Unknown/duplicate/replaced references and mismatched Runtime
Business/version/task associations reject; an empty subset remains empty, including empty queries.
The caller must perform current eligibility, field visibility, redaction and egress checks first.

agent-context/1 has exactly seven closed, immutable layers in descending precedence:
platform runtime policy, pinned Agent instruction, authorized capability context, current Runtime
projections, Conversation history, user input, retrieved/external content. Platform policy cannot
be supplied or overridden by input. Every layer has business_authority=none: even versioned Agent
instructions cannot grant permission, confirm Human intent or change Business rules/state.
History/user/external content and all field/description text are untrusted. History accepts only
user/assistant provenance, not system/developer/tool nomination. No secret/provider credential field,
network effect, model generation, permission engine or context-to-fact write exists in this module.

## Persistence and rollback

### Query routing and retained assistant responses

The trusted AgentRouter currently admits only assembled, exact, available collection Query
capabilities whose current Human Business authorization and S3 projections pass. Filtering occurs
before the model Port receives capability names or data. Empty eligibility returns no_match without
calling the model. A closed model classification can nominate only those exact publication IDs;
unassembled or unauthorized selections reject. Single, ambiguous, no-match and explicit clarification
remain distinct; no model text or classification confirms an Action or becomes a Business fact.

The model runs outside platform transactions/security locks. Current owner/entry, dependencies and
Business eligibility are checked again before returning choices; revocation during generation cannot
retain access. The convenience route operation rejects an ambient transaction rather than performing
network work under its security latch. This interpretation has no execution authority.

The trusted ConversationRouting worker derives original owner/input from one accepted Turn. It
commits a unique immutable claim (exact source, input/context hashes and all presented references)
with the routing lifecycle before the model call. On return it rechecks owner/current entry,
Conversation revision, exact claim and current capability visibility, then atomically retains one
assistant response and completed Turn. Completed means a response is ready, never Business success.
Model clarification text is untrusted; if any presented reference loses visibility during latency,
that free text is discarded. Current exact selections alone may survive.

Completed retry returns the stored response after current admission without another model call.
History reads conservatively revalidate every original presented capability, including unselected
ones potentially echoed in model text; revocation denies return but does not rewrite history.
Provider faults mark the attempt failed without storing raw diagnostics. Routing/failed attempts
are not silently redispatched: a retained claim may represent an already billed provider request.
The evidence kind is explicitly test_adapter or, under CR-S6-AGENT-INTENT-REAL-001, real_provider
for one ledger-backed call per routing claim (`agent-runtime-test.v2.md`); neither is quality evidence.

Migration 0033_conversation owns platform_conversation heads, immutable revisions and atomic Outbox.
Restrictive Human/Agent/version/entry-history references and source guards protect exact associations;
initial creation must match the then-current entry head. Archive preserves all source fields; later
application admission uses current policy, not the source trigger as an authorization mechanism.
All writes are parameterized and share the platform security transaction. Operational rollback
pauses admission and retains history; fixture down is atomic/restrictive, never CASCADE.

Migration 0034_conversation_turn adds owned turns, immutable user messages, turn revisions and atomic
turn Outbox in the same schema. Creation pins the then-active Conversation revision/owner/exact Agent
Version/hash. Deferred exact message/current-revision references reject partial records. Writes and
reads validate message association and input hash. Cancellation cannot rewrite creation sources.
0034 fixture down owns only those new objects and retains all 0033/Agent/Business facts; unknown
downstream references block the complete rollback transaction.

0036 adds routing claims and assistant responses with exact source associations, immutable history
and an additive accepted/routing/completed/failed/cancelled Turn lifecycle. It does not edit 0034.
Fixture down restores the prior lifecycle only when no expanded lifecycle evidence exists; otherwise
it fails closed and retains all facts. Up is repeatable. No downgrade erases a completed/failed claim.

## Ordinary Runtime delivery and composition

`ConversationRuntimeWorker` polls at most 100 committed accepted ordinary-runtime Turns ordered by
their creation Outbox, excluding archived Conversations, candidate-test mode and existing routing
claims. It derives the stored original Human, checks current evidence-backed availability and
resolves that Agent's exact TEST model policy before using the existing durable routing worker.
It never resets failed/in-flight attempts, borrows tester grants, selects a default model or
dispatches Business effects. Repeating a completed Turn rechecks admission without model replay.
A domain rejection (`AgentError` or `AccessDeniedError`) records that Turn by id and status and
continues the same round after it. A database or connection error still stops the batch. The
poll cursor follows creation order, so a rejected head is not visited twice in that round.
This is not a persistent terminal state, a resilient scheduler, or an automatic retry. An
already claimed failure stays retained and is not replayed.

The interaction GET is owner-only and ordinary-runtime-only. It conservatively rechecks original
response visibility and returns only selected capabilities plus their current authorized S3
instance/task/start projections. Plural targets remain plural; no first target or model text is
treated as Human intent. Disabled availability immediately denies even a completed response read,
without deleting history. The closed response omits private layered context and model instructions.
No GET, message POST or browser-submitted result starts a worker or confirms/dispatches an Action.

`build_agent_runtime_services` composes one consistent entry/Conversation/Turn/worker/interaction/
Query/Action graph from explicit operator-supplied services and exact TEST model bindings.
`create_app(..., agent_runtime_services=...)` installs that complete graph only alongside an
authenticated AccessApplication. Construction does not read/write a database, migrate, grant,
test or enable anything. Missing model bindings stay missing; the default production composition
still does not select a model. Gateway dispatch endpoint/signing and callback verifier keys are
separate trusted configuration, never HTTP body fields or inferred from this graph.

Query dispatch, explicit Human Action preparation/confirmation and receipt contracts are documented
in `agent-invocation.v1.md` and `conversation-action.v1.md`; evidence/explicit availability in
`agent-runtime-test.v1.md`. Ordinary polling/interaction tests use real PostgreSQL and actual pinned
Gateway prerequisite evidence, with explicit model/OIDC/Workflow test substitutes. They do not
prove a real Flowable end-to-end run, production activation or model quality.

## Approved TEST ordinary and published-knowledge replies — 2026-10-31

CR-WORKORDER-AGENT-REPLY-001 A–C extends the response path without adding routing
outcomes or rewriting historical rows/hashes. `no_match` means no Business capability
was selected. Its assistant text may be a bounded ordinary reply from the approved
provider result, or a platform-local quotation from exact assembled published knowledge.
Neither response offers, confirms, dispatches or claims a Business action.

The explicit provider reply is transient classification output, distinct from
clarification and from retained Business results. The stored assistant text uses the
existing response field. Current owner/entry and knowledge source access are checked
at test/availability, each turn and history reads. Unresolved knowledge denies;
resolved knowledge never enters the provider prompt. Knowledge provenance and limits
are defined in `agent-published-knowledge.v1.md`. Existing capability routing, separate
Human confirmation, revocation, idempotency, metering and unknown/no-retry rules remain.

## 修订：智能体会话可检索知识并把原文交给模型 — 2026-11-19

用户决定（2026-11-19）：“检索到的原文可以发给模型”；“在智能体里选了知识库就是同意”。本节修订上文
“已解析知识永不进入模型提示”的规则，原文保留为历史记录。智能体会话在该智能体有 `extra_knowledge` 时提供固定工具
`search_knowledge(query)`，返回 `{"hits":[{knowledge,version,source,location,text,receipt}],"omitted":n}`；
调用记入 `session_attachment_calls`，不属于能力工具调用，评估与路由判定忽略它。详细规则见
`agent-published-knowledge.v1.md` 的同日修订。

## Human-approved 2026-11-20 CR-AGENT-EXTERNAL-QUERY-001

对话工具新增外部查询工具：`enterprise_query` 能力对应一个 `query_*` 工具，参数由声明的、映射自业务输入字段的输入生成（类型、`maxLength`、枚举、必填来自字段定义）；调用者身份输入由平台填入，不是参数。
每轮最多 5 次外部查询，超出返回工具错误“本轮外部查询次数已达上限”；结果按结果映射落到业务字段后原样返回（CR-MODEL-FIELD-UNMASK-20261223 起不再做逐字段出口过滤）；调用记录写入 `session_attachment_calls` 之外的现有查询工具日志并带能力账本调用 ID。这些工具计入路由评估。

## Human-approved 2026-11-21 平台策略按 ID 跟随（用户原话“平台策略按 ID 跟随”）

业务字段 `egress_policy` 引用**平台级**出域策略时按策略 ID 跟随：引用中的版本仅作编写证据，不再要求等于当前修订；出域决定始终使用当前修订，收紧（移除目的地或分级、停用、拒绝策略）立即生效，策略缺失仍然失败关闭。业务级与部署级策略的引用保持精确修订。适用位置：运行依赖校验（`FrozenEgressCatalog`）与建模目录（`EgressModelingResourceCatalog`，就绪与可执行检查经此解析）。

## Human-approved 2026-11-23 CR-AGENT-EXTERNAL-QUERY-001（A-2 外部写入）

`offer_*` 会话工具新增企业写入形态：参数 `{fields}`（声明的、来自业务字段的输入），仅生成待确认的提议，目标 `enterprise_action`，仅支持 DSH 会话来源（旧的单轮路由路径与智能体运行时动作测试明确拒绝：`action_selection_invalid`、`enterprise_action_runtime_test_unsupported`）。确认后执行在事务内只登记能力调用（`conversation_action`）与执行关联（`platform_agent.enterprise_action_executions`），由 Worker 在事务外调用，调用前重新检查确认的当前权限与会话 active。企业写入不计入每轮 5 次的外部查询上限。界面在确认后每 2 秒轮询回执至多 60 秒，显示 执行中/已完成/执行失败/结果待核实。

### 会话基础工具与版本的基础能力（R8）

固定工具 `current_time`、`list_attachments`/`read_attachment`、`search_knowledge` 由智能体版本的
`base_capabilities` 决定：缺省（旧版本）保持原规则（时钟总是提供，附件工具在附件桥接已配置时提供，知识检索在已选知识库时提供）；
显式列表时仅提供“已列出且前置条件满足”的工具。未提供的工具被调用时按 `session_tool_not_registered` 拒绝。
旧版本的 `tools_hash` 不变。系统提示中的附件/知识说明同样只在对应工具被提供时出现。

### 待办列表工具 `list_my_tasks`（CR-AGENT-MY-TASKS-20261223）

固定工具，无参数。本轮上下文里智能体有至少一个业务能力（非企业能力）时提供，与 `base_capabilities` 无关；提供时它计入 `tools_hash`，
系统提示增加一段只关于取数的说明。返回提问人**现在需要办理**的未结束待办（与待办提醒的接收人同一判定：未认领任务看候选人，其余看在办参与人或代理人），
限智能体装配的业务版本：超时优先、到期最近、最新在前，最多 10 条明细并给出总数。每条含业务、环节、申请人、发起时间、状态（待认领 / 待办理 /
被退回，待办理）、摘要、时限、退回原因、可办理的操作，以及仅供调用工具的 `查询目标`、`办理目标`。`查询目标` 在本轮可直接用于对应查询工具；
`办理目标` 仅在已是办理工具可选目标时给出。调用记录（`session_attachment_calls`，迁移 0176）只保存总数和任务编号，不保存内容，会话卡片不展示。
读取人被拒绝返回 `my_tasks_access_denied`。定向查询未提供或同时提供 `target_id`、`keyword` 时，模型收到的是改正说明而不是错误码。

