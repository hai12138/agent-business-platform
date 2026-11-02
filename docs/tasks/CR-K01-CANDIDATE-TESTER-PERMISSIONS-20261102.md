# 设备报修 r26：候选测试者的最小 Platform 权限补充

STATUS: APPROVED P + P1 — Human 于 2026-11-02 批准以下精确三项权限；NOT APPLIED，尚未提交实际授权。
SOURCE: `codex/workorder-publish-20261031`，原权限审计 HEAD `821e96a`；发布恢复实现 checkpoint `41ce9a8`。原审计只读源码；后续合成浏览器、静态检查及局部 Web 同步事实单列如下。

## Human 决定 — 2026-11-02

Human 明确批准 P + P1：在既有 source-reader Platform Role 上追加且仅追加本文件三行——
冻结 r26 的 `business_publication/read`、`business_publication/test`，以及同一报修 Business 的
`business_definition/read`。P1 明确包含这个 Business 的历史定义元数据（含旧 r14），不包含旧实例
运行数据或旧版本执行资格。P2 未选择；不新增 publish/disable、模型、凭据、管理员或相邻 authoring 权限。

该决定授权后续通过现有正常权限 UI 核对完整策略、成员及 expected_version 并提交三行；本记录更新时
尚未实际应用，不能据此宣称甲乙已能登录或满足候选测试权限交集。三张发布恢复合成页面另已获 Human
视觉通过，范围见下文；权限审批和视觉确认均不能替代新密码设置所需的人类接管，也不代表账号已启用。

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

## P — 既有 source-reader 角色追加精确权限（已批准，尚未执行）

推荐复用本轮已创建的专用 Platform Role `b298c0af-0147-45c0-ace3-bb349e6f06b7`，code
`k01-workorder-source-reader-20261031`，在其完整当前策略集上追加本节两行和 P1 的一行。
仅甲 `ffb985cb-3410-42f6-bfed-8442a9bd2cce`、乙 `0a1c67b3-8cdd-4b41-bede-8d9f730dff81`
成为成员（原账号方案已经批准此成员边界；先读回实际成员，未知成员不能照方案假定不存在）。
M、丙不加入，不创建第三个 Platform Role；已有 knowledge/File/Agent read 行、明确 deny 与其他事实全部保持。
这确实扩展原 source-reader 的用途，Human 已对本次具体三行作出明确批准，不能宣称原账号方案已经包含。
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

## 已选择 P1 的页面读权边界

现有 `/businesses/{id}/capabilities?version=…&candidate=…` 不能只靠上面两行打开完整功能：
`BusinessDetailWorkspace.tsx:33–43` 先读 Business 列表并要求该 Business 可见；
`RealBusinessPublication.tsx:24–31` 再读取整个 versions 集合。
`business/api.py:234–245` 与 `business/application.py:19–38` 都以
`business_definition/read`、resource_id=Business UUID 校验，不按冻结版本缩小读取。
发布 catalogue 也额外做该 Business read (`agent/publication_catalogue.py:51–63`)。

**方案 P1（Human 已明确批准复用现有页面及这一读权扩大）：**在同一现有 source-reader 角色再加一行
`platform / business_definition / read / allow / TEST / explicit_resources`
`resource_ids=[99bf7c6b-81d1-4f41-a557-56d7e9c42a8e]`，两个 Business 字段为空。
它允许读取这个 Business 的定义、修订历史和各冻结版本元数据，**包括旧 r14 的定义元数据**；
不能宣称只读 r26。它不授旧/新工单实例读取、旧版本执行、定义编辑、模型或发布权。
已批准对 R/U/N `:103`“不给旧版本读写资格”的表述作精确例外：仅此 Business 历史定义元数据 read，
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
Human 已在上述一次具体决定中选定 P1 并接受读权差异；P2 仅保留为未选备选，不实施候选专用页面。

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
Business resource read；本补充不预造实例 ID、不授全部旧工单读取。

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

## 已授权 UI 缺陷与已完成修复（不是新权限审批项目）

依据 `docs/baseline/EXECUTION_PROTOCOL.md:22–27` 的普通缺失实现规则及已批 CLOSE3 C `:108–126`，
同一 `CandidateTest` 内恢复 M 消费甲乙持久证据属于既有发布链修复；未发现 P0 明确要求 tester=publisher。
`PublicationService.publish` (`agent/publication.py:235–272`) 当前只核 M 的 publish、当前 frozen dependencies
和 exact candidate/digest 的 passing_test，没有要求 evidence.actor_id 等于 M。

以下保留修复前问题与约束，行号指原审计源码；实现已在 `41ce9a8` 完成。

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

## 权限实际验收与可撤销步骤（仍待执行）

- 授权前后使用真正甲乙登录；grant 前 publication test 拒绝，不用401当无权403。
  授权后只允许此冻结 Version；其他 Business/旧Version publication/test仍拒绝。甲乙publish/disable仍拒绝。
  P1已获批，实际验收仍须单独验证旧定义元数据可读，旧运行实例数据仍由 S3拒绝，不写“旧版本全部不可读”。
- 同一新实例由甲 start/submit、乙两节点 claim/submit/complete；甲 Query；persisted test actor各自准确，
  M按原candidate发布。每动作证据与command唯一；当前候选/role撤权、错人、错版本和丙拒绝保留。
- UI回归：无本地证据但服务端passed可发布；无passed409零成功；wrong digest/其他candidate/旧版本拒绝；
  POST成功后GET丢失/首回执丢失、双击、刷新、403/404/空页、同人续期/换人、迟回不清新锁；恢复仅GET、
  每次原发布POST计数不增加。既有测试断言保留，跑相关client/component、typecheck/lint/build及受影响browser路径。
- 正常 UI 读取现有 source-reader role/完整规则/成员→仅追加已批三行预览→expected_version PUT→精确读回→仅甲乙assignment读回；
  未知写入只读核实，无盲重试，不手写grant SQL、不改变其他规则。记录已有role及实际assignment/policy版本与trace。
- 如以后明确撤销，正常策略编辑只去掉本轮新增三行；source-reader 原 knowledge/File/Agent 规则及成员用途保持，
  当前snapshot/expected_version/明确确认。默认仍按既有批准保留复验；不自动删除历史/账号/角色。

## 原审批表达与最终决定

“是否批准在既有仅供甲乙的 source-reader Platform Role 上追加三行：只对冻结 r26 UUID 授 business_publication/read、test；
为沿用现有页面，另授同一报修 Business 的 business_definition/read（包括其历史定义元数据，不能限到 r26），
不授任何 publish/model/admin，也不扩大旧运行实例权限？若不接受历史定义读，保留前两行方案，先明确选受限候选页面路径。”

此问句只覆盖既有角色的三项具体新增权限及 P1 的元数据例外。M 分主体发布与 unknown 回执修复沿既有授权执行，
不作为重复申请批准项。原审计没有授予权限、执行候选测试或发布。Human 已批准 P + P1；下列已完成验证只覆盖发布恢复修复，不证明真实三账号/r26 候选执行，也不宣称 K01 完成。


## 发布恢复修复、验证和局部部署 — 2026-11-02

本地 checkpoint `41ce9a8` 包含九个 Web 文件：三个生产文件、三个定向测试文件和三个桌面/390px
合成 fixture 文件。`RealBusinessPublication.tsx` 允许无本地 evidence 的 M 明确请求服务器核验其他
测试者已存的精确通过证据；本页 failed evidence 仍阻断发布。`business-test-publication.ts` 保留现有
协议并校验 catalogue 的 candidate/digest/hash/mapping/declaration；新增
`business-publication-pending.ts` 只保存 actor、精确候选/版本/摘要和回执标识，不保存业务输入或凭据。
发送前持久锁定，取得合法 publication ID 后先保存再 GET（包括从 catalogue 首次发现 ID），之后只读
该 ID；未知 POST 的空页、403/404及无效响应不清锁。刷新/重开/同人续期保持锁，换人隔离，旧响应
不能清除新 intent。停用未知同样只读核实，disabled 不因再发布启用。独立审查核对九个最终文件摘要，
已发现的“catalogue 首次取得 ID 后 GET 失败未 pin”问题已修复并加入回归，没有剩余必修项。

定向三组 **101 PASS / 0 skipped**；完整 Web **3978 PASS / 0 failures / 0 errors / 0 skipped**，
611 个输入文件在运行前后摘要一致。最终完整 typecheck、lint、build 均通过，合成 fixture 独立严格
typecheck 通过。最初严格检查的 TS5112（命令缺 `--ignoreConfig`）与 TS2322（合成版本缺必须的
`runtime_definition`）失败记录均保留，修复后才通过；历史全 Web 3946 PASS / 2 FAIL 等旧结果未覆盖。

真实组件/客户端配合有限合成 transport 的浏览器复验覆盖：他人通过证据发布；本页失败阻断；
未知 POST 经空页/404、整页刷新、403、续期、重开、换人后仅只读恢复，原发布 POST 保持一次；
已知 publication ID 的 GET 丢失、404 及恢复只读原 ID，catalogue GET 为零；390px 视口保留锁和操作提示。
这是合成环境事实，不代表甲乙已授权或 r26 已通过测试。无证据 409、权限 403、错候选/摘要、存储失败、
迟回和禁用状态还由定向测试验证，不能据自动化单独推定真实环境通过。

Human 已对以下三张合成页面作出视觉通过：

| 页面 | 证据文件 | SHA-256 |
| --- | --- | --- |
| 他人证据发布成功 | `publication-other-actor-success-20261102.png` | `56dcd23dbdfa552bb3d33f8bca31a47e1e8533b7610bff9f137540c882f9b9ce` |
| 已知发布 ID / 404 保锁 | `publication-known-id-404-lock-20261102.png` | `b3f33978b81d1b75a87ebc041a2ab7f17ff59061d3ca765c6cb255e1caf2f97f` |
| 390px / 404 保锁 | `publication-404-lock-narrow-390-20261102.png` | `4af98bda65ee5bd6525808af913d1af553e4d331b23ff0abb030aff097bd1810` |

运行 Web 仅同步上述三个生产文件，另 501 个源文件及一次性私有 overlay 保持原样；未重启 API。
同步回执 `publication-web-sync-40b72a6184af4875844de1197efa3268/receipt.json` SHA-256：
`f361d394286a0be781b208ae6703568cfe61137d4eac103218b00de7d705e1cb`。这一步没有新增权限、endpoint、
schema 或凭据变更；真实 r26 无证据发布拒绝的浏览器及只读核验见下文，保持负例的证据边界。

| 验证回执 | SHA-256 |
| --- | --- |
| `publication-recovery-final-manifest-20261102.json` | `750dd50f2eca27f7c2cdc0757435856c72e9aa01ed813938d2eeb66e82b2a655` |
| `publication-full-web-47229fbe63eb46e184a215afb405107b/manifest.json` | `ce0587cfe6d890eb12ec0ba41473314b47ed0adb2aa0cea8fe3520bcc61c6a9d` |
| `publication-full-web-47229fbe63eb46e184a215afb405107b/tests.xml` | `5e0243a515407f7f284e9f79799bc41c673ec39b0cdd1a5569a0253c1c7c533f` |
| `publication-final-static-b414819d447544a2b86bb85a30c1c7db/manifest.json` | `3319a452d3721144476099c15ccbfc513dceb405360d403a7f7a703b551f80bd` |
| `publication-recovery-browser-20261102.json` | `306b8ee007d6009212fdd83011fc42b1ba5a6ed0b053996488064e694ce55b4e` |


### 真实 r26 无证据发布负例 — 2026-11-02

运行页面重新加载后已出现新确认控件。M 对原“完成设备报修工单”候选
`9fccfdcb-4ed2-47d8-8b80-f6e8b955685d`（digest
`e46cd93229a5b6178ea1ffe1b10ddcc66abd7809109bb37dc9b91ec4976f38fe`）
勾选精确候选确认并只点击一次发布。页面返回“前置条件不满足或修订已变化”，确认框复位为 0，
发布按钮禁用，没有成功提示。部署客户端仅将 HTTP 409 映射为该提示；本次没有抓取网络原始响应，
因此这是浏览器观察加部署源码映射支持的 409 负例，不能伪称原始网络状态证据。

随后有界只读 PostgreSQL `BEGIN READ ONLY` / `ROLLBACK` 于
`2026-11-02T04:51:21.79275+00:00` 核对同一 r26：**candidates=7、tests=0、publications=0**，
并确认上述精确候选及摘要相同。这证明本次缺证据请求没有制造测试成功或发布记录，不代表候选测试、
正式发布或 Agent 后继版本已通过；没有执行 Query/Action，也未应用 P/P1 三行权限。

回执 `publication-r26-no-evidence-rejected-20261102.json` SHA-256：
`be260b1953635fffd9a80b466e66ee55c23439740ed25a0e1dc9bb40c963a08c`；
截图 `publication-r26-no-evidence-rejected-20261102.png` SHA-256：
`8ffe095ad2a7c431c88e9409f1fef93b938b38d959a18b2569e27de327bfe456`。
该真实负例截图未另取得 Human 视觉批准；此前三张视觉通过仍仅覆盖各自合成页面。
