# 设备报修 r26：候选测试者的最小 Platform 权限补充草稿

STATUS: PROPOSED — 仅既有专用角色的三项新增权限需要 Human 决定；本文件没有实施任何授权。
SOURCE: `codex/workorder-publish-20261031`，审计 HEAD `821e96a`。只读源码审计，无 API/DB/browser 调用。

## 已有事实与准确缺口

同一 Business `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`，新冻结 r26
`ba7f1d1d-a5cb-43e6-bafa-7953358f624c`，TEST deployment
`72d86077-8a2c-4951-9bca-0afeda177f6a` 已 ready（主任务提供的事实）。七个新 policy/ref 已确认。
这不是本轮候选测试通过或发布完成；旧 r14/Agent/实例的通过证据不替代新版本。

M 可以在原有独立 `business_publication/test` 下准备候选；实际 Query/Action 测试还必须由同一个
Human 通过当前 capability grant、冻结 policy 的角色/范围要求和 S3 当前资格。`admin_test`
只是测试来源，不绕过上述交集。M 没有本轮三个专用 Business Role，不能替代甲乙执行。
甲乙即使已有本轮 Business/S3 授权，仍缺独立 Platform publication test/read；准备候选本身不授予它们。

准确来源：`contracts/business-publication.v1.md:24–31,47–55,87–106,111–124`；
`apps/api/agent_platform_api/agent/capability_queries.py:45–62,78–93`；
`agent/authorization.py:125–143`。原账号 CR `:105–114` 明确排除甲乙的其他 Platform 权限、发布管理保留 M；
R/U/N `:51–58` 保留这些边界。因此本补充只申请这项具体授权差额。

## P — 既有 source-reader 角色追加精确权限（待批准，不已执行）

推荐复用本轮已创建的专用 Platform Role `b298c0af-0147-45c0-ace3-bb349e6f06b7`，code
`k01-workorder-source-reader-20261031`，在其完整当前策略集上追加本节两行和 P1 的一行。
仅甲 `ffb985cb-3410-42f6-bfed-8442a9bd2cce`、乙 `0a1c67b3-8cdd-4b41-bede-8d9f730dff81`
成为成员（原账号方案已经批准此成员边界；先读回实际成员，未知成员不能照方案假定不存在）。
M、丙不加入，不创建第三个 Platform Role；已有 knowledge/File/Agent read 行、明确 deny 与其他事实全部保持。
这确实扩展原 source-reader 的用途，所以本次必须明确批准具体三行，不能宣称原账号方案已包含。
单独新建 tester 角色虽可隔离撤销，但多一个对象且成员完全相同；本轮不推荐或实施该备选。

| 新 allow 行 | domain / environment | scope / resource_ids | 真实覆盖与限制 |
| --- | --- | --- | --- |
| `business_publication/read` | platform / TEST | explicit_resources / `[ba7f1d1d-a5cb-43e6-bafa-7953358f624c]` | 仅这个冻结版本的候选和发布元数据；不是工单实例读取 |
| `business_publication/test` | platform / TEST | explicit_resources / `[ba7f1d1d-a5cb-43e6-bafa-7953358f624c]` | 同版本候选准备及测试入口；执行仍受甲乙各自 Business/S3 交集约束 |

两行 `business_id=null, business_version_id=null`：这不是失去版本限制，而是现有 Platform contract
把**冻结版本 UUID 作为 resource_id**。不要误填 Business UUID、candidate UUID 或平台规则的
`business_version_id` 字段。`AgentAuthorization.require_platform` (`agent/authorization.py:33–51`)
构造 TEST/Platform/version-target、其 Business 字段为空；`authorization/engine.py:24–39,51–59`
逐字段匹配并以 explicit_resources 检查该 target。因此能限制 r26，但现有 catalog 不能再把这两个
Platform 动作缩成“仅某一个 candidate 或某几个 capability”；同版本其他候选的元数据/准备也在权限内。
实际 Action/Query 的七项分工仍由既有 Business capability/S3 授权控制，不能以此解释为任意执行。

不增加 `publish/disable`、Business 定义写入/冻结、Agent 管理/测试/发布、模型/凭据、安装管理员，
不改变 M 的发布主体、不把 M 加进本轮 Business Roles。原三 Business Roles/授权方案继续独立核实，
不因本补充自动授予或重授。本轮 assignment/grant 默认按既有 Human 决定保留供复验；不自动撤销。

## 必须透明选择的页面读权边界

现有 `/businesses/{id}/capabilities?version=…&candidate=…` 不能只靠上面两行打开完整功能：
`BusinessDetailWorkspace.tsx:33–43` 先读 Business 列表并要求该 Business 可见；
`RealBusinessPublication.tsx:24–31` 再读取整个 versions 集合。
`business/api.py:234–245` 与 `business/application.py:19–38` 都以
`business_definition/read`、resource_id=Business UUID 校验，不按冻结版本缩小读取。
发布 catalogue 也额外做该 Business read (`agent/publication_catalogue.py:51–63`)。

**方案 P1（推荐复用现有页面，但须明确批准这一读权扩大）：**在同一现有 source-reader 角色再加一行
`platform / business_definition / read / allow / TEST / explicit_resources`
`resource_ids=[99bf7c6b-81d1-4f41-a557-56d7e9c42a8e]`，两个 Business 字段为空。
它允许读取这个 Business 的定义、修订历史和各冻结版本元数据，**包括旧 r14 的定义元数据**；
不能宣称只读 r26。它不授旧/新工单实例读取、旧版本执行、定义编辑、模型或发布权。
这需要对 R/U/N `:103`“不给旧版本读写资格”的表述作精确例外：仅此 Business 历史定义元数据 read，
旧版本运行数据和执行权限仍不变。现有 Platform 规则编辑器已能表达三行，无 catalog/API 变更
(`GranularRolePolicyEditor.tsx:105–132`，`authorization/catalog.py:38–40,58–61`)。

**方案 P2（更小权限，不暗中授 P1）：**只批准上面两行，另在既有能力页面的 exact candidate
上下文提供受限测试展示，直接读现有 GET candidate，不挂载完整 Business 设计器/版本列表。
它不是当前已可用入口：现有 `decodeCandidate` 必须拿完整 Frozen BusinessVersion 对比声明/hash
(`data/business-test-publication.ts:78–87`)；要实现需另做闭合的 candidate-only DTO/展示并保留
精确 Business/version/candidate/digest 来源核对，不能伪造 Frozen 对象或偷读 versions。
正常 Action 字段可以沿既有 Runtime interaction 当前权限读取；丢失首次 Action 回执时，现有
frozen-field 恢复表单仍依赖完整版本 (`businessActionRecoveryFields:89–113`)，缺信息必须保持未知锁，
不能补推字段或重发。P2 不增加 GET 协议，但比 P1 多一个受限 UI 实现范围，当前不作已实现或等价恢复的承诺。
本草稿不自动选择并实施 P1，也不为绕开权限悄悄实现 P2；主任务应把读权差异包含在一次具体决定中。

## 逐端点所需权限，不补相邻管理权

| 端点/操作 | 本补充差额 | 既有必须条件 |
| --- | --- | --- |
| GET `/v1/access/session` | 无新动作 | 正常已验证 Human；不传 actor/角色事实 |
| GET `/v1/businesses`、`/{business}/versions` 等现有完整页面定义读取 | 仅 P1 增 `business_definition/read` exact Business | 当前读取权限；列表只显示允许行 |
| GET `/v1/business-capability-publications/candidates/{candidate}` | P 的 `read` exact frozen Version | 服务端从 stored candidate 得到 target |
| POST `/candidates` | P 的 `test` exact Version；正常仍由 M 准备 | frozen readiness、精确声明/映射；不能细化为只准备七个 ID |
| POST `/candidates/{id}/tests` | P 的 `test` | 甲 query capability + frozen requirement + S3 self-owned 行过滤；乙无 query grant仍拒绝 |
| POST `/candidates/{id}/action-tests` | P 的 `test` | 甲 start/submit；乙 dispatch claim/submit、handle claim/complete；全部现有 S3 当前校验 |
| GET `/action-tests/{intent}`；POST `/action-tests/{intent}/evidence` | P 的 `test`，不是新 receipt action | 原 intent owner 当前 Human +同 capability/S3 校验；成功 receipt 才能记录证据 |
| GET Runtime deployments/start-interaction/task-interaction/receipt | 不新增 Platform 动作 | 沿已批准 execute、human_task、必要的 exact instance read；不授 workflow_deployment/deploy |
| POST `/candidates/{id}/publish` | 甲乙无新增权 | M 原 `business_publication/publish`；服务端核对 exact candidate/digest 的持久 passing evidence |
| GET `/business-capability-publications/{publication}` / catalogue | P 的 read；catalogue另需 P1 Business read | 精确版本过滤、当前权限；空列表不证明不存在 |

没有发现候选执行本身额外要求 `business_definition/read`、模型权或 `business_role/read`；定义读是
现有整页/目录装配需求，不是服务端测试授权条件。页面其他可选资源/Analyst读取报错不能成为增加
相邻权限的理由。S3 task interaction 若需乙读新实例，仍按原账号 CR `:96–98` 只加实际新实例 ID 的
Business resource read；本草稿不预造实例 ID、不授全部旧工单读取。

## 七候选的完整读取链复核

- **发起**：`RealBusinessPublication.tsx:129,147` 先 GET workflow-deployments，再 GET
  start-interaction。外层 HTTP 只派发原 runtime service (`authorization/http.py:736–746`)；
  `runtime/api.py:147–165` 传当前 Human；`runtime/queries.py:105–143` 每个 deployment 优先
  `require_start`，满足甲原 `business_resource/execute` 就可见并读字段；仅不满足时才尝试 deploy 管理权。
  `runtime/authorization.py:87–112` 的 execute target 是 deployment UUID，Business/Version 精确匹配；
  因而如选 explicit_resources，值是实际 `72d86077-8a2c-4951-9bca-0afeda177f6a`，不是 Business UUID。
  当前目录只有 `workflow_deployment/deploy`，没有 `workflow_deployment/read` (`authorization/catalog.py:84`)；
  本轮**无需也不能发明 deployment/read，更无需给甲 deploy**。start-interaction 不另要求 business_resource/read。
- **提交、调度 claim/submit、处理 claim/complete**：五项走 task interaction → 当前 human_task/read/关系 →
  每个 action 的现有 S3 校验。`runtime/queries.py:187–222` 使用 `TaskActionService.read` 后内部取固定
  Blueprint/instance；`runtime/task_action_service.py:60–95` 只核 task read/当前候选/参与关系，没有
  require_instance_read 调用。故这一个候选 Action 表单无需额外给乙全部实例读取；若后续实际另打开
  instance detail，则 `queries.py:145–164` 独立要求实例 read，只能按原批准给该新实例 ID。
- **查询**：先 publication/test，再本版 query capability；集合逐行 S3 read 过滤；甲 self_owned
  取实际 applicant，空结果合法但不绕过 capability。此处没有定义 authoring read、模型或供应商请求。
- **七项共同的 frozen dependencies**：`agent/publication.py:158–166` 对本轮 policy-reference 分支明确
  使用 trusted frozen runtime validation，不是当前 author 的 catalog；`agent/runtime_dependencies.py:48–76`
  使用 `FrozenPolicyCatalog`，`business/policy_resolution.py:50–60,90–96,152–169,177–197` 从 exact
  stored policy/head/role version 核当前有效性，不调用管理 read。Role/Knowledge 经
  `persistence/business_resources.py:83–146` 读取当前精确可用事实与发布源状态，不借执行人的 authoring
  role/read、business_policy_management/read、knowledge/file download 权。
  因而不需把 M 的 policy 管理、role/read、source 管理或模型读权转授甲乙。这里的可用性不代表授予
  Agent 知识问答的 source read；后者仍按原 source-reader 清单独立授权，当前不扩大。
- 现有完整页面会并行尝试 authoring 资源/readiness/Analyst 附属读取，它们的拒绝只显示错误，不应以
  消除这些错误为由授 authoring/model 权。候选和版本的必要数据由 P/P1 与当前 Runtime 合同提供。

## 已授权 UI 缺陷修复建议（不是新权限审批项目）

依据 `docs/baseline/EXECUTION_PROTOCOL.md:22–27` 的普通缺失实现规则及已批 CLOSE3 C `:108–126`，
同一 `CandidateTest` 内恢复 M 消费甲乙持久证据属于既有发布链修复；未发现 P0 明确要求 tester=publisher。
`PublicationService.publish` (`agent/publication.py:235–272`) 当前只核 M 的 publish、当前 frozen dependencies
和 exact candidate/digest 的 passing_test，没有要求 evidence.actor_id 等于 M。

1. 移除 `RealBusinessPublication.tsx:111` 对本组件临时 `evidence.state==='passed'` 或 `queryUnknown`
   的唯一依赖。M 恢复 exact candidate 后，可勾选明确确认再请求**服务端核实已存通过证据后发布**。
   不渲染本地假 passed，不把候选可读当已测试。无证据必须原 409，零 publication；权限撤销必须403。
2. 一并修本行的 unknown-publish 缺口：当前 POST→GET 的中途失败虽置 unverifiedPublication，却没锁住
   current 为空时的再次 POST；刷新也丢内存状态。发布前保留 stable Human + exact candidate/digest/version
   的最小 pending 关联（非业务字段、非 token）；同人续期/刷新/重开恢复该锁，换人隔离，存储失败不写。
   已收到合法 publication ID 后必须先保留再 GET；GET 失败只读原 ID。POST 回执未知而 ID 未知时仅用
   **现有 catalogue GET** 按 exact candidate/digest/hash/mapping 寻找并再 GET 对应 publication；有界读取、
   无唯一精确匹配/空页/403/404/无效响应均保持未知，不能再 POST 或把空结果当失败。
3. 已确认原请求被明确拒绝与未知回执分开；exact pending 比较后才可清锁，迟到旧响应不能删新锁。
   当前 disabled 发布保留 disabled；不得用“再发布”重新启用。保留 commit-before-response/backend checks。
4. 不新增 GET tests/evidence 协议，不允许甲乙 publish，不增加后端权限/DTO/schema，不改变 Query/Action
   测试语义。优先涉及 `features/RealBusinessPublication.tsx`、`data/business-test-publication.ts`
   及两对应测试；如最小 pending helper 独立文件有利可新增，但不扩为通用发布系统。

## 验证与可撤销步骤（计划，不是已通过）

- 授权前后使用真正甲乙登录；grant 前 publication test 拒绝，不用401当无权403。
  授权后只允许此冻结 Version；其他 Business/旧Version publication/test仍拒绝。甲乙publish/disable仍拒绝。
  P1若获批，单独承认并验证旧定义元数据可读，旧运行实例数据仍由 S3拒绝，不写“旧版本全部不可读”。
- 同一新实例由甲 start/submit、乙两节点 claim/submit/complete；甲 Query；persisted test actor各自准确，
  M按原candidate发布。每动作证据与command唯一；当前候选/role撤权、错人、错版本和丙拒绝保留。
- UI回归：无本地证据但服务端passed可发布；无passed409零成功；wrong digest/其他candidate/旧版本拒绝；
  POST成功后GET丢失/首回执丢失、双击、刷新、403/404/空页、同人续期/换人、迟回不清新锁；恢复仅GET、
  每次原发布POST计数不增加。既有测试断言保留，跑相关client/component、typecheck/lint/build及受影响browser路径。
- 正常 UI 读取现有 source-reader role/完整规则/成员→仅追加已批三行预览→expected_version PUT→精确读回→仅甲乙assignment读回；
  未知写入只读核实，无盲重试，不手写grant SQL、不改变其他规则。记录已有role及实际assignment/policy版本与trace。
- 如以后明确撤销，正常策略编辑只去掉本轮新增三行；source-reader 原 knowledge/File/Agent 规则及成员用途保持，
  当前snapshot/expected_version/明确确认。默认仍按既有批准保留复验；不自动删除历史/账号/角色。

## 审批表达建议

“是否批准在既有仅供甲乙的 source-reader Platform Role 上追加三行：只对冻结 r26 UUID 授 business_publication/read、test；
为沿用现有页面，另授同一报修 Business 的 business_definition/read（包括其历史定义元数据，不能限到 r26），
不授任何 publish/model/admin，也不扩大旧运行实例权限？若不接受历史定义读，保留前两行方案，先明确选受限候选页面路径。”

此问句只覆盖既有角色的三项具体新增权限及 P1 的元数据例外。M 分主体发布与 unknown 回执修复沿既有授权执行，
不作为重复申请批准项。本审计没有授予权限、执行候选测试或发布；未运行验证，不宣称 K01 完成。
