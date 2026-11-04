# 发布与运行补齐方案

状态：**APPROVED A–D（2026-11-04），实现与本地验证进行中**。任务分支
`codex/release-center-20261103`，起点 `5d03f1d`。当前请求是完善发布与运行功能；
已实现产品代码、权限目录与 SQL，并按单独批准的清单安装当前库；浏览器写路径仍在
验证，不能据此宣称生产发布可用。下方准备期记录保留当时事实。

最新范围决定：Human 表示暂无外部测试应用，要求“先完成本地部分”，并批准同一 Agent
的精确 H5 执行方案。本地 Web/H5 发布、绑定、暂停恢复、旧会话保留与身份负例已通过；
验收为 **PASS_WITH_LIMITATIONS**，详情见 [本地验收](RELEASE-CENTER-LOCAL-ACCEPTANCE-20261104.md)
及 [H5 执行](RELEASE-CENTER-H5-EXECUTION-20261104.md)。A–D 全范围仍未完成，PROD 运行桥
与外部适配器实现尚缺；不将本次本地交付记为完整 V1 或生产准入。

## 当前事实与冲突报告

1. `apps/web/src/features/RealCapabilityState.tsx` 在真实模式拦截全部 `/releases`
   页面。`ReleaseWorkspace`、`release.ts` 的发布、回滚和渠道操作使用预览存储，
   不能通过删除拦截直接接入真实环境。
2. `contracts/business-publication.v1.md`、`agent-entry.v1.md`、
   `agent-runtime-test.v1.md` 仅批准 TEST。`runtime/domain.py` 的 WorkflowDeployment、
   `agent/entry_domain.py` 的运行配置和 `agent/availability_domain.py` 的可用性均固定
   `environment=TEST`。生产入口不能将这些事实或 TEST 权限重新标为 PROD。
3. `contracts/notification-channel.v1.md` 只提供 TEST 本地通知记录元数据，明确没有
   外部投递；它不是 Web/H5/企业微信/飞书的会话渠道绑定。
4. 旧 [S7 A0](S7-A0-coordination-20261010.md) 记载过实现授权，但后来的
   [release/v1 D2 决定](RELEASE-V1-BRANCH.md#not-yet-included-decision-d2-card-t01)
   明确将五个 S7 旁支提交保留为参考，要求 P4 重新设计和审批。现有
   [S7 设计](S7-release-channel-design-20261010.md) 仍为 PROPOSED；
   [待办队列](RELEASE-V1-QUEUE-20261023.md) 的 H04/P4 仍为后续发布范围。

**需要的决定**：以本次 A–D 取代“只参考、暂不接入”的 S7 范围限制，批准在当前任务
分支重新实现与验证；不导入旧分支，也不把旧代码或预览验证当作新验收结果。
这不是重新申请普通终端、浏览器或已授权的最小本地同步权限。

依据：[AGENTS](../../AGENTS.md) Scope guardrails 及
[Execution Protocol](../baseline/EXECUTION_PROTOCOL.md#actions-requiring-a-change-request)
要求冻结 API、schema 和权限变更先有具体 CR。暂停相关实现，保留全部原事实。

## A：真实概览与版本对比

- 沿用 P01/P03 及 `/releases`、`/releases/versions`、`/releases/channels`，页面顶部
  Tab 切换；不新增侧栏菜单。复用现有组件，并按本轮简约要求减少重复说明。
- 展示可访问的 Agent、精确版本、TEST 配置、可用状态、发布历史和依赖对比。
  现有 TEST 启用与新的发布部署分别标识，不能将冻结、工作流部署或能力数量当作
  生产发布数。版本比较使用留存快照，不重新拼装历史内容。
- 统计由后端在当前权限下计算并明确环境、口径和时间范围；缺少来源显示“—”，
  读取失败显示错误，不能把失败或未加载当作 0。列表采用有界分页。
- 现有 TEST 配置/停用操作复用原契约、原权限和回执；不增加自动发布或自动测试。

## B：持久化发布、暂停恢复与回滚

- 新的版本化发布契约，独立保留候选、预检、部署、路由历史和命令回执。候选由
  服务端读取精确 Agent 版本及业务/能力/知识/模型等依赖，并固定内容摘要。
- 明确选择版本和目标环境；TEST→PROD 使用相同不可变内容，环境配置另行绑定与
  核验。禁止 latest 替换、重新装配或用 TEST 授权执行 PROD。
- 预检列出每项 Query/Action、工作流、知识、模型及目标渠道的真实验证来源。
  一个 Query 通过不能代表全部能力；跨测试人仅提供获授权的最小验证摘要，不暴露
  其私有会话或输入。缺项阻止发布，并提供可定位的修复入口。
- 发布与渠道路由切换在服务端明确确认后提交；部署创建成功与入口已接管是不同
  状态。原请求回执、当前路由分别读取，避免把历史成功显示为当前版本。
- 生命周期为 active / paused / disabled；disabled 为终态。暂停、停用在依赖
  故障时仍可执行，恢复必须重新通过当前检查。暂停阻止新会话；既有会话和已排队
  命令保持原版本及原有逐请求权限检查，不隐式取消或重新绑定。
- 回滚仅允许选择同一渠道历史中、当前仍可用的部署，改变新会话路由。原工单、
  已完成任务、外部结果、确认与审计保留，不执行数据库 down 或业务补偿。
- 每项写操作使用 actor＋operation＋idempotency key＋完整请求摘要、expected
  revision、明确确认及理由；领域变更、回执与 Outbox 原子提交。响应丢失保留原
  请求并核实，不换 key 重发。重复读取历史回执不得再次切换当前路由。

## C：渠道配置与共享运行入口

- 会话渠道配置与现有本地通知渠道分别建模。Web/H5 接通真实配置、版本绑定、
  受众、启停、验证结果和历史；入口使用当前路由，旧会话继续固定原版本。
- 复用 P05–P08 的企业微信、飞书、API 配置页面，补齐类型明确的保存、修改、
  连接验证、状态和回执。凭据使用已有受控引用，不进入列表、回执和日志。
- 外部渠道适配共享 Conversation/Interaction Schema；用户映射、确认、任务操作、
  去重及结果回显与 Web/H5 一致。API 的 Service Identity 不得冒充 Human。
- 没有真实企业应用、外部服务凭据及可到达回调地址时，允许保存配置并明确列出
  缺项，不显示“已连接”，不发送真实消息。完整外部 E2E 需要用户提供实际测试
  应用及目标；这项缺失应作为限制保留，不能被合成数据替代。

## D：契约、权限、数据兼容与当前服务验证

### 拟批准的边界

- 发布独立权限：`agent_release/read,capture,preflight,promote,rollback,pause,resume,disable`。
  渠道独立权限：`conversation_channel_binding/read,create,update,verify`；启停和版本
  绑定由 update 管理，回滚另需目标 deployment 的 rollback。全部使用当前 Human、
  目标环境、存储对象与原 Data Scope；不自动授予管理员或扩大现有 TEST 权限。
- 新增公开契约限定在发布资源、受控验证摘要、会话渠道及环境运行桥接；旧 TEST
  DTO、历史 hash 和接口保留。新运行桥接必须贯穿入口、工作流/能力派发与授权，
  不能只在页面或入口加一个环境字段。缺少可信环境验证时拒绝接管路由。
- 仅用现有 PostgreSQL、事务、Outbox、授权与引擎适配器，不新增依赖。新增表采用
  追加迁移；不重写既有迁移、不删表、不重建卷。0066/0067 的旧保留号先核对登记
  与实际库，不能按旁支历史直接安装。
- 本方案批准代码、契约、权限目录及增量 SQL 的编制和验证。当前库实际安装必须
  在精确 SQL、影响清单、备份/恢复核对准备好后提交执行审阅；不能把此前知识库
  四脚本安装批准用于本次。真实账号授权也通过正式管理入口提交具体草稿。

### 验收与执行

在当前 `local_acceptance_manual`、localhost 服务内推进，保留同一业务与 Agent
及原已完成实例；不恢复被暂停的 DSH 套件，不重跑历史失败 S，不扩大模型费用。

1. A 完成后用真实 TEST 数据验证列表、统计、分页、版本对比和刷新。
2. B 验证发布/暂停/恢复/回滚的事务、幂等、并发冲突、撤权、缺少依赖、响应丢失
   与原请求恢复；证明回滚前后原实例、版本、任务和业务事实不变。
3. C 验证 Web/H5 新会话跟随新路由、旧会话保持原版本、身份与受众负例；外部渠道
   按实际可用条件另记真实集成结果。
4. 跑变更相关 Python、Web、契约、类型、lint、构建与数据库检查；浏览器复验三个
   Tab、成功/失败/待核实弹窗、390px、键盘与截图；人工视觉另行记录。
5. 通过后只同步审核文件到既有运行副本，保留原回退副本；API 如需重启，沿用已
   批最小方式。失败时关闭新功能入口并恢复兼容代码，追加记录与历史数据保留。

**实际 PROD 发布、生产迁移、外部消息发送、付费调用不由本方案批准。** 本地模拟
PROD 的测试只能证明代码，不构成生产验收。仍遵守原“不要进入 PROD”边界；生产
执行需在功能、证据与具体目标准备完成后单独决定。

## 影响文件与完成定义

预期新增 `release_governance/`、会话渠道模块、独立持久化/迁移、类型化 Web client
和真实发布页面；有限修改 main/composition、authorization catalog/facts、runtime
环境桥接、App 路由与原 P 系列页面。批准后同步拥有该规则的 Product/Domain/
Architecture/Access/UI 基线、契约、Figma 映射及测试记录，不修改 Figma 文件。

完整请求尚未完成。开发、自动化、本地真实验证、人工视觉与外部/生产验证分别
报告；只有对应事实成立才开放该操作并移除相应未开放提示。

本轮只完成核对与可审阅方案。受保护的 20 个 Python/集成文件、node_modules 及根
目录原未跟踪文件保持不变。仅本地文档检查点，不合入 release/v1，不推送/PR。
决定前不复制旧 S7 旁支、不移除真实页面拦截、不新增权限或数据库对象。

本轮检查：baseline 验证、文档 diff/空白和 20 个受保护文件的 SHA-256 核对通过。
未运行产品单元/集成/浏览器/视觉及生产检查，因为尚无产品实现变化；旧结果不作为
本轮通过证据。整体请求状态为 **FAIL（尚未完成，范围决定待确认）**，不是已实现
功能的测试失败。下一步仅为取得 A–D 或较小范围决定后执行对应实现。

## 2026-11-04 执行授权

Human 明确回复“批准 A–D，继续实现与本地验证”。该决定替代本文件所列 S7 范围
等待状态；上文准备期 FAIL 只描述批准前检查点。实际当前库安装、账号授权及生产/
外部发送仍按 D 的明确边界执行。起点 ff7684e，原 20 个修改及 node_modules 继续保护。

### Implementation checkpoint (not acceptance)

Real source overview, fixed-snapshot comparison, typed persisted command service, channel forms
and request recovery are implemented. Eight-table SQL is prepared, not installed. A separate exact
current-database execution review was presented; no inherited SQL/grant approval was reused.
The TEST new-entry hook is default off until explicit composition. Original availability and old
conversations remain separate. PROD runtime and external receive/send/identity adapters are still
outstanding; their missing checks remain blocking. Tests/status are in PROJECT_STATUS.

### Retained storage execution approval and outcome

Human approved the exact current TEST eight-table installation review. SQL SHA-256
`76a7579ccb3ad279bc6ee3f51156b7ac7826d71299107b7cedd2692298fa670f` passed its current
rollback transaction, then committed eight empty tables. Original 220 table counts/ordered data
summaries match. A protected pg_dump archive passed pg_restore --list; no full restore was executed.
Original credential-server forwarding and closed launch environment remain. Explicit TEST release
composition was installed; API/gateway health passed, provider calls zero. No permissions granted.
Live overview read five TEST configurations and four enabled records; full write-path acceptance
remains pending the precise normal-UI grant draft.

### Current-service continuation

Human approved the normal-UI draft for the 12 release/channel permissions and exactly one local
administrator member. Their subsequent correction makes all 12 actions `all` within TEST, replacing
the draft's owner-only mutation scope; it does not remove authentication or change existing grants.
At this checkpoint the grant is still unsubmitted. Reload exposed an untrusted localhost certificate;
the Human approved local certificate trust repair, and macOS confirmation is pending.

Additional PostgreSQL probes generated 15 command writes from the implemented repository and
forced deferred constraints after each; immutable history, duplicate command, revision jump,
disabled-terminal and missing-receipt negatives were rejected. The whole transaction rolled back
and all eight release table row counts are unchanged. These used synthetic command authority and
the existing immutable r5 source, so they do not replace browser/authentication validation. The first
probe preparation hit the expected audience-widening guard before any SQL write; corrected probe
audience uses an existing declared test user. Nine focused Python tests now pass in total.

### Preflight dependency follow-up

Checkpoint `4cee0a7` retains the initial implementation. The follow-up reports each Query/Action
separately, validates each pinned extra knowledge/source under the current Human and compares the
current model binding with the saved test-evidence digest. Publish, resume and binding recheck the
actual command Human; new entry uses the entering Human. No model/provider request is made.
Ten relevant Python tests and focused strict typing/lint pass; the client typecheck and six tests pass.
The exact two API files and one Web client were synchronized and the original closed launcher was
restarted; health checks passed, retained unknowns and credential forwarding remain unchanged.
The storage probes were repeated after this change and still rolled back with unchanged counts.

Browser reload now reports NET::ERR_CERT_AUTHORITY_INVALID. The presented localhost certificate
has a valid signature and hostname, but no local trust. Human explicitly authorized local trust
repair and all 12 TEST permission scopes; the OS confirmation is still pending. Until it completes,
normal-UI policy/member save, authenticated publication/lifecycle/routing tests, current visual and
network-fault browser checks remain unrun. PROD bridge and external adapters are unfinished code,
separately from the intentionally unexecuted PROD and real external delivery. No original work order,
Agent version, paused DSH suite, dependency gate, release/v1 branch or remote was changed.


### Actual browser continuation — 2026-11-04

The Human completed the macOS confirmation. Local SSL trust and the normal-UI TEST/all policy
revision 38 with the sole administrator member are now applied; earlier pending statements above
retain their historical scope. The existing Chrome insecure indicator remains separately noted.

Actual Web candidate/preflight/release, lifecycle, channel switch/rollback, pinned old/new
conversations, denied identity and three lost-response/receipt-404 recoveries passed. Six retained
historical table fingerprints match. UI fixes and 4,081 passing Web tests are documented in the
[current-service acceptance record](RELEASE-CENTER-LOCAL-ACCEPTANCE-20261104.md).

A–D remains unfinished: PROD bridge and external adapters are missing implementation, H5 has only
its correct undeclared-channel negative, and the latest actual visual approval is pending. No
additional provider call, production operation, external delivery or release-line merge occurred.


### H5 successor prepared

After checkpoint `2295423`, approved C was used to freeze the same Agent at r6 with Web/H5 intent.
Only that intent changed; old versions, seven capabilities, knowledge and model references are
preserved. The [exact execution review](RELEASE-CENTER-H5-EXECUTION-20261104.md) covers the unsaved
A/B entry draft, the existing two exact-version tester grants and one real H5 Query request.
Human decision is pending under D's actual-grant and paid-execution boundary. Twelve relevant
release regressions, focused strict typing and lint pass; Web stays on r5. This is not H5 success,
PROD/external implementation completion or a new permission to call a provider.
