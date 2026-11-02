# CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-001

STATUS: APPROVED — Human 于 2026-11-02 明确批准“R/U/N，继续同路径修复与复验”。
批准范围为下列 R/U/N；实现、真实授权和验收状态分别记录，不以批准代替通过。
BRANCH: `codex/workorder-publish-20261031`。

## CONFLICT REPORT：已批准账号方案与真实角色范围不一致

既有 [三账号方案](CR-K01-TEST-ACCOUNTS-20261031.md) 要求甲乙仅获得同一报修业务 Vnext 的
权限，同时要求将乙加入原部门主管角色、保留该角色全部原策略。2026-11-02 正常浏览器确认
角色 `c77c3c9b-4f0b-46b2-9592-e000273da278`（部门主管，code
`fictional-dept-manager-20261015`）在策略版本 11 已有五条规则，全部指向另一业务
`7df3a7e3-889e-435e-8301-e72e398f1946`、版本 `bcea6ea9-0c9d-4a6d-9666-9e26cdc63331`，
其中 `business_resource/read` 是该业务/版本内 all。把乙加入会继承这些旧业务权限。
申请人和设备管理员当前各显示零条规则，不能声称它们已有跨业务授权；但是向这两个旧角色
追加新 Vnext 规则，也会把新规则同时授给它们的其他既有成员。

[Role contract](../../contracts/role-catalog.v1.md) 明定 Business Role 为 enterprise-global，
assignment 仅接受 platform_user_id，不能给某个成员追加 Business/Version 限制。
[Access contract](../../contracts/access-control.v1.md) 的完整策略 PUT 已支持
resource/action/scope/Business/Version；当前后端目录和 validate_policy 已支持所需的
business_resource 与 human_task，无需新 API、权限目录或数据库结构。

另有两个正常 Web 入口缺口：

- `apps/web/src/features/BusinessRoleCapabilityGrant.tsx` 和
  `apps/web/src/data/business-role-policy.ts` 只允许 business_capability/query|action。
  它们不能录入已批准的 human_task/read|claim|submit|complete、business_resource/read|execute。
  UI_BASELINE 的 K03 段和 FROZEN_UI_RULES 将该入口明确限于能力查询/操作，因此需扩展该 UI 边界。
- 已有节点“指定其他已有角色”仅修改 requirement binding；真实候选资格还独立读取
  runtime_definition 的 assignment.scope.role_ids 与 action.target_scope.role_ids。
  后端已有 `SetRuntimeDefinition` 提案，但 Web ModelingOperation 未暴露手工入口。
  只换需求绑定会留下旧运行角色，不能宣称新角色可办理。

已停止本轮角色分配和策略写入。三名新 Human/身份绑定已完成，但 Keycloak 仍 disabled，
没有新凭据、角色 assignment 或 grant。旧业务、角色、策略、实例没有修改。

## 已批准 R、U、N

### R — 仅本轮新增三个专用 Business Role

在现有角色目录创建三个空策略角色；先 exact code 预查，碰撞即停，不复用未知对象。
服务生成真实 ID，读回后再选择，不把这些测试 ID 写入产品代码。

| code | 名称 | 本轮唯一成员 |
| --- | --- | --- |
| k01-workorder-applicant-20261102 | 设备报修验收申请人 | 甲 ffb985cb-3410-42f6-bfed-8442a9bd2cce |
| k01-workorder-dispatcher-20261102 | 设备报修验收调度人 | 乙 0a1c67b3-8cdd-4b41-bede-8d9f730dff81 |
| k01-workorder-handler-20261102 | 设备报修验收处理人 | 乙 0a1c67b3-8cdd-4b41-bede-8d9f730dff81 |

丙不加入任何业务角色。替换的只是原账号方案中本轮要采用的角色对象，不改角色模型。
所有旧角色的成员、策略和历史保持。新角色和本轮精确测试授权按原批准保留供复验。
原两个专用 Platform Role 的最小用途及账号边界保持不变。

仍只操作业务 `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e` 和 Agent
`14f13701-c336-4728-a5a6-ced0bbbd9d1d` 的后继版本。正常提案/确认更新草稿需求绑定、
运行候选/目标角色及七能力策略引用；独立冻结后读取真实 Vnext ID，再录入原方案精确 grant。
保留修订 14、旧发布、全部旧实例；不发 Analyst 模型消息，不另建业务。

### U — 扩展现有业务角色权限编辑器的有限输入

保留原能力规则入口，在相同弹窗补充以下既有目录动作与范围：

- business_capability/query|action：仍为 exact capability ID / TEST / exact Business+Version。
- business_resource/read：self_owned 或显式实例 ID；execute：仅 TEST / exact Business+Version。
- human_task/read|claim：仅 TEST / exact Business+Version，可表达该边界内 all；
  submit|complete：self_owned。显式资源范围必须填写真实资源 ID。

以上是 UI 可表达的上限，实际授权仍按原账号方案逐行核对；不给乙跨旧实例 all-read。
若办理确需读实例，待甲创建后仅追加该实例 ID 的 explicit_resources/read。
只使用当前服务端目录中的动作及原 public complete-set PUT；不扩展 API/catalog/schema，
不开放任意 JSON、不增加新导航、Figma 文件、自动授权或跨环境控制。
完整旧集合保持，expected_version 乐观并发、原/latest 对比、独立确认、当前权复检、
逐项结果和未知回执只读核实保持。不得用前端显隐替代后端授权。

### N — 在现有节点内显式编辑候选/目标角色集合

只增加已有 human-task 节点的 role_ids 选择入口，候选来自当前可读、有效的真实角色。
分别显示当前候选集合与各既有动作的 target_scope 集合，使用精确 ID、无默认勾选。
仅对原本存在的 scope 编辑 role_ids；不隐式新增 scope、动作、节点或 assignment 模式。
其他字段、组织边界、user_ids、选择规则、动作定义与数据字段逐字保持。

使用现有 set_runtime_definition typed proposal：读取当前草稿→生成完整定义且只改已选节点
对应 role_ids→显示服务端完整 diff→独立确认。禁止从泳道/需求绑定静默推导运行权限。
角色需求绑定和七能力策略引用仍各走已有正式入口并核实；确认后服务器负责 Business Draft 修订递增。
工作流 artifact revision 与 Draft revision 不同：原公开契约禁止同 workflow ID/revision 的不同 artifact。
普通手工提案不使用 Analyst-only normalize；同一 typed proposal 因而附带既有 set_workflow，
只把 workflow.revision 声明为该 workflow 已读完整历史的最大修订加一，其他 workflow 内容保持。
服务器仍校验 artifact 唯一性与 expected_revision，并在完整 diff 中显示这项版本元数据变化；
这不是新 workflow、节点/模式编辑或 API 修改。历史读取失败或整数边界不合法时拒绝提案。
并发、权限撤销、未知回执与刷新/重开保留原意图，不重复提交未知写入。
不手改冻结快照，不修改 runtime engine、API、权限模型、迁移或候选判定规则。

## 验证与兼容恢复

1. 三人正常登录与绑定相符；授予规则前证明已登录但无该业务权限，不能用 401 替代 403。
2. U：目录变化/无权/跨版本/无效范围拒绝；完整规则和明确 deny 保留；并发与失联回执不重放；
   同人续期和换人隔离；恢复读取不把较新集合误当原提交成功。
3. N：仅目标 role_ids 变化；所有未授权字段和其他节点保持；当前真实角色资格与完整 schema
   验证；提案 diff、独立确认、并发/重开/未知写入；不调用 Analyst。
4. 相关既有 Web 测试、typecheck/lint/build；真实浏览器走受影响路径，补桌面/390px 和 Human
   视觉确认。用同一业务 Vnext 及同一 Agent 后继版本复验甲提交、乙调度处理、丙负例。
5. 验证甲乙未获得旧业务/旧版本读写资格；原角色集合及既有成员不变。仅重复受影响路径。
6. 恢复以正常角色/策略版本操作关闭本次新资格；不删除角色、历史、用户、业务或实例。
   未知结果先核实，不直接逆向提交。默认按原批准保留账号及测试权限，不自动撤销。

需批准的来源是 AGENTS.md 的冻结权限/UI规则及原账号 CR 明确排除新产品代码；本方案只申请
R 的对象替换、U/N 的现有页面扩展。真实模型跨主体委托、RAGFlow 准入、现有 TEST 四条 SQL、
Docker VM 容量变更、PROD、旧 S 重试及 release/v1 合入均不在此次范围。
