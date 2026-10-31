# CR-K01-CLOSE3-ACCEPTANCE-001 — 同一报修业务的目标验收

STATUS: APPROVED 2026-10-31。Human 已明确批准下列 A–D；当前三账号创建及保留复验已由后续补充批准；尚未创建账号或完成各人实际登录。
BRANCH: `codex/workorder-publish-20261031`，核验代码基点 `c700a41`。
本记录不将 K01、旧 S 或 GATE-DEP-01 标为通过。批准不代替具体主体选择、当前授权校验或安全传输；尚未执行账户 grant、目标迁移或后继版本启用。

## 1. 来源、目标与保护

Human 已要求“全仓测试、全部独立集成套件、网络故障注入、人工视觉验收、撤回和取消；RAGFlow 接入，完善 K01 和 GATE-DEP-01 到完成”。
[本轮范围](WORKORDER-EXTENDED-QUALIFICATION-20261031.md)恢复推进，但保留真实账户 grant、目标 schema 变更和旧 S 重试的具体操作审批。
依据 [BPP 当前任务卡](K01-BPP-IMPLEMENTATION-CARDS-20261023.md)的 CLOSE-3 剩余矩阵、
[已批准三批 CR](CR-K01-BPP-CONVERGE-001-20261024.md)第 4、7、8 节、
[原 A–F CR](CR-K01-BPP-001-business-permission-policy-20261023.md)第 7、9 节，
以及 Domain、Access、Architecture、Execution、V1 DoD 和 `contracts/business-permission-policy.v1.md`。
P0 > P1 > P2 > P3 > P4 > P5 不变；本提案修改具体目标验收方案，不重写旧状态或削弱授权合同。

只使用现有 `local_acceptance_manual`，地址保持 localhost；不操作 PROD，不启动旧 S 副本或原旧目标/R 环境。
同一 Business：`99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`；同一 Agent：`14f13701-c336-4728-a5a6-ced0bbbd9d1d`。
现有冻结修订 14 / 版本 `d5c7e6f1-4771-4f92-8b88-0c12eed2ef9b` 保持，hash 为
`6678d7d8332715ec9df04a8d892bc65ce0b76655d0eed58d2c288fb73376c387`。
已有 Agent 版本、发布、知识绑定、两张原完成工单及本轮其他验收实例均保留。
策略引用只能进入同一业务的新草稿修订、新冻结版本；不改旧 snapshot/hash，不另建业务。
新版本号/UUID由服务产生，不能预分配假的 Frozen Version 供 grant 使用。

已完成 Model/Egress、BPP CLOSE-1/2、A 备份、R 恢复及原门禁证据复用；新差异和当前目标条件另验。
K01 的 Data Source/Credential 后续仍归 K06；RAGFlow 准入单独执行，不用知识检索通过替代 BPP 验收。
此处请求闭合已批准 Model/Egress + BPP 最小范围，不宣称原 B04 全种类、全 V1 或旧目标交付完成。

## 2. 2026-10-31 manual 只读盘点

所有数据库查询均为 `BEGIN READ ONLY` 中的 SELECT；无 DDL/DML、grant、模型请求、浏览器写入或旧 S 操作。
仅核对权限/归属/版本元数据及匿名计数；不读取姓名、账号、个人资料、密钥、令牌或密码。

| 核对项 | 已观察事实 | 不得扩大解释 |
| --- | --- | --- |
| migration 记录机制 | 当前未发现数据库 migration ledger；现有安装器按固定 manifest 验证源码后安装 | 不凭最大编号声称 74 项全部经当前完整结构验证；禁止重跑 fresh-schema 安装器 |
| 0075–0077 | `platform_business_policy` 的 7 表、8 函数、21 个非内部 trigger 存在，21 个均启用；8 个函数体规范化空白后与登记源码逐字一致 | 已有 schema 无须重复安装；完整约束/FK/索引比对是后续只读准备，差异须停止 |
| 0078 | `runtime_test_claim_source_guard()` 函数体与本次已批准 0078 源码一致 | 本 CR 不再次申请或执行 0078，不扩大其知识条款 |
| policy 组合配置 | 当前私有 launcher 明确把 management/runtime 两开关置 True；候选 credential server 保留双分支转发 | 源配置证据与实际进程装载证据分开；执行前补安全的运行服务投影/精确制品核对，不读全进程环境 |
| 当前权限版本 | TEST，`policy_version=11` | 此后每步仍需当前授权，不能缓存本次盘点为运行许可 |
| 当前 Human | enabled、1 个 enabled 绑定；10 个 active Business Role；1 条有效 TEST/all `installation_admin/access` | 不能用该管理员证明“无业务 grant 的普通员工被拒绝” |
| 该 Human 的目标策略管理权 | 对本报修 Business 匹配的 `business_policy_management` grant 为 0；已有此类授权仅指向别的业务 | admin/menu/development 不补齐这五项独立权限；不能挪用另一业务授权 |
| 其他 Human | 2 名 enabled 且各有 1 个 enabled 身份绑定；均无 installation_admin，其中一名有 1 个 active Business Role，另一名为 0 | 数据存在不证明用户可登录或同意参与；待 Human 指定，不猜账号、不创建身份 |
| 目标策略事实 | 本业务 policy heads=0、policy runtime audit=0；本 Business 当前 live Business policy rows=0 | 旧 inline 链成功有已批准的安装管理员规则解释，不是 BPP 已验收 |
| 当前业务事实 | 点时观察：草稿 revision 14；4 实例为 3 completed + 1 running；23 命令全 succeeded（deploy 2 / start 4 / task 17） | 本轮其他测试仍可推进；这不是两次稳定观察，也不授权处理该 running 实例 |

已对照的 migration 源码 SHA-256：

- 0075：`2a91f3c333ce95d9e32d0fe749a684ae38b2e971c9c0d8eb1c3705fd8ce857a5`
- 0076：`4c4e47342f5b3f62be73a15998076caac1a8d385ebc99739b94c3ce3b2523d63`
- 0077：`4fda055776ddb330d484927f7a77721fafe991dd0f478f6bfbdb8df43723b03f`
- 0078：`9f5672eaae17ffb95284b624030375aebbe850c61ac8e3f843e7e078e2dd6f93`

## 3. A — 旧 S 保留 FAIL；改以 manual 完成当前目标安全证明

请求批准把本次 CLOSE-3 的目标明确为现有 manual，同一报修业务/Agent；旧 S 的副本、卷、失败证据和旧目标启动阻断保持。
不重试 S，不将失败关闭解释为 S 通过。此为有界验收目标/证据方案修订；批准前不能自行替代原门。

原 S 的七集合已从其保留操作方案核对，后续仅通过 manual 已配置、受保护的公开 Flowable HTTP 适配边界读取：
`/runtime/process-instances`、`/runtime/tasks`、`/management/jobs`、`/management/timer-jobs`、
`/management/deadletter-jobs`、`/management/suspended-jobs`、`/management/history-jobs`。
不得读取 Flowable 私有表补洞；不得打印 Basic 凭据，凭据由既有受信进程/操作者私有传输提供。
请求无代理/重定向、超时和响应上限；沿用分页 size=100、最多 100 页、总数一致及 ID 去重。
401/403/404、未知 shape、分页漂移或不可映射对象均记未证实，禁止把错误作空集合。

| 原 S 所证明的事项 | manual 拟执行的对应证据 | 等价范围 / 不可替代处 |
| --- | --- | --- |
| 公开流程/任务事实 | 完整读取 process-instances/tasks；平台 deployment.definition_id、instance.process_instance_id、human_task.engine_task_id/instance_id 对照 | 能证明当前 manual 的映射；不能证明旧 S 所属旧目标的 2 流程/2 任务 |
| jobs/timers 等五集合 | 完整读取五个 management 集合，保留数量、关联、状态与脱敏摘要 | 空且已知才支持无待执行引擎工作结论；非空不执行/删除/迁移，逐项阻断或另取具体决定 |
| 至少 5 秒稳定观察 | 两次完整分页观察间隔至少 5 秒；同期平台命令、实例、任务投影及 guard/schema 摘要对照 | 先与本轮其他写入测试协调静默窗口；不得为凑相等暂停/改引擎；变化无法解释即未证实 |
| 副本禁止 async/schema update | 读取当前服务的安全配置投影、启动证据和精确镜像/代码；确认没有此次观察触发启动或迁移 | manual 已在运行，其 executor 模式不能伪称为旧副本 async=false；不能追溯证明旧 S 启动安全 |
| 原库 backup/restore 及 62 表 328 行 | 旧 A/R/S 证据原样保留；另做 manual 的当前备份、受限恢复验证和保留清单 | 旧备份不自动覆盖今天 manual；当前数据证据也不补旧克隆的未完成检查 |
| 旧目标安全启动 | 本方案不启动或启用旧目标 | 不可替代；旧目标继续保持原阻断，后续若要恢复须另行操作方案 |

新目标的完整验收通过，可记录“manual 上的 K01/BPP 最小闭环通过；旧 S 历史失败保留”。
若 Human 要求旧目标也交付，本替代不足，K01 对该目标仍未完成；不能靠更名关闭其剩余门。

## 4. B — 人员和最小权限操作，逐项批准后执行

**后续已批准补充：** Human 没有可用账号，已批准 [三账号及精确授权方案](CR-K01-TEST-ACCOUNTS-20261031.md)，
包括三个无密码新测试身份、两个专用 Platform Role 和测试后保留。以下为原准备约束；涉及不得新建身份/Role、
待 Human 指定现有账号和默认回收的内容，以该明确补充为准。当前实际阻点是 master 管理入口，恢复方案尚待批准。

不新建 Role，不猜用户，不读取/重置密码，不手写 SQL grant。由既有安全管理 API/UI执行明确主体、Role、TEST及资源范围的审批项，记录 actor、前后 policy_version、trace 和可撤销的新增 grant/assignment IDs。
现有其他业务的规则/角色分配不得改写；本轮当前管理员的宽授权不得作为非管理员运行证据。

角色分工建议：M 为当前管理/安全操作者；甲、乙为两名相互独立、非 installation_admin 的 Human。
甲办理申请，乙认领并完成调度/处理；乙可同时绑定现有部门主管、设备管理员角色，但不能宣称三人分角色。
两名现存非管理员可供 Human 指定后分别实际登录验证；尚未证实能登录，不把匿名计数当人员授权。
原 CR 的独立未授权丙仍需满足：若没有第三名可用非管理员，需 Human 提供该参与人，或另行明确批准等价负例方案；本草案默认保留三主体标准，不以甲/乙的同一个身份冒充丙。

| 主体/用途 | 精确资源动作与范围 | 当前缺口/实施条件 |
| --- | --- | --- |
| M 策略管理 | Platform `business_policy_management/read,create,update,disable,enable`，TEST，`explicit_resources=[本 Business UUID]` | 五项当前均缺，必须批准明确现有 Platform Role/主体和新增规则；不授 all，不扩 admin/bootstrap |
| M 原有配置链 | `business_definition/read,update,bind,propose,confirm,freeze`；涉及 Role 用 `business_role/read`；部署 `workflow_deployment/deploy`；发布 `business_publication/read,test,publish`；Agent `agent_definition/read,update,freeze` 与 `agent_test_runtime/read,test,deploy` | 逐项用现有当前授权校验；已有有效权不重复授予，不以本表创造新 action |
| 甲现有角色 | 当前业务所用申请人 Role 的有效 assignment | 指定甲后核对 exact Role/current 状态；只补经批的缺项 |
| 甲能力运行 | 新冻结 Business/Version 下 `business_capability/action`，仅发起和提交申请的 capability IDs；`business_capability/query`，仅原查询 capability ID | 先在未授予阶段证明拒绝，再经独立安全操作授予；不使用 M 做该负例 |
| 甲 S3 | 同一 Business/新 Version 的 `business_resource/execute`；`business_resource/read` 为 `self_owned`；提交任务 `human_task/read,submit` 为 `self_owned` | 能力 grant 与 S3 grant 分别需要；self_owned取权威 applicant/唯一参与人，不能取会话 owner |
| 乙现有角色 | 当前部门主管、设备管理员 Role 的有效 assignment | 两角色名称不是授权；当前候选资格和唯一参与人仍须实际成立 |
| 乙能力运行 | 新版本 `business_capability/action`，仅调度 claim/submit 和处理 claim/complete 四个 capability IDs | 不授发起或甲的查询权限；精确操作映射保持 |
| 乙 S3 | 新版本 `human_task/read,claim` 仅现有候选资格允许的任务；认领后 `human_task/submit,complete` 为 `self_owned` | claim 前未拥有任务，不能虚构 self_owned；有界 all 仍限精确 Business/Version 并受 S3 candidate/relation/state守卫。若需读取工单，最小 `business_resource/read` 范围另列确定 |
| 丙拒绝 | 可登录/可见入口与执行权限分开；不给本 Business 执行 grant | 需要独立非管理员主体；分别验证发起、他人任务、他人实例读取拒绝，不能以页面隐藏替代服务器拒绝 |

Agent runtime entry 的 exact Agent Version/channel/subject 配置须通过现有服务更新，不发明 `agent_runtime` grant。
现有模型策略使用 credential owner 的边界不能被新用户绕过：先用既有合成意图/结构化确认验证策略消费者并明确标记，不新增模型调用；真实模型多用户调用如被 owner 条件阻断，单列当前合同/操作者条件，不复制密钥或冒充身份。
知识仍为原精确已发布引用；是否给甲/乙 `knowledge_asset/read`、原 `file/read` 等当前读权须列明具体资源再批，未授权不扩大。

## 5. C — 同一业务新版本的策略引用与交付路径

审批范围请求包括：在原设计器为既有七能力配置独立 policy 精确版、确认、重新冻结；新版本部署/候选/测试/发布；在同一 Agent 创建后继版本并测试启用。旧版仍可读，既有实例固定旧版。
不新发 Analyst 消息；原字段、节点、知识绑定和业务不重建。创建 policy 默认 disabled；显式 enable 后才能选 current version，需求绑定本身不是执行引用。

| 既有能力 | 既有 ID | 拟独立策略操作/约束 |
| --- | --- | --- |
| 查询工单 | `8b378768-e488-40cb-87ac-ddbcf29ff28e` | query；保留明确能力范围，配合 S3 self_owned 读权验证仅本人可见 |
| 发起报修 | `8a1468d1-0433-4717-8973-693a06b14758` | action/start，申请人，精确能力范围 |
| 提交申请 | `79b0346e-15ea-4b94-a3d7-49ae9f0e4a76` | action/submit，申请人；唯一当前参与人和当前任务状态 |
| 调度认领 | `84366d36-2848-4d08-bbd1-12ab4c2b260c` | action/claim，部门主管；现有候选关系 |
| 调度提交 | `d73dbc6c-90f4-40f9-8d9d-db201e379492` | action/submit，部门主管；唯一当前参与人 |
| 处理认领 | `bb397811-d3ff-41a6-af94-88d40698886f` | action/claim，设备管理员；现有候选关系 |
| 处理完成 | `a90dfded-40b7-4f33-aaae-234d78af116a` | action/complete，设备管理员；唯一当前参与人 |

当前七项 inline requirement 都使用精确 capability `explicit_resources`；替换后保留已有角色/动作/范围，另验证当前 live grant/S3 逐行过滤。
原 CR 的采购 approve/单实例 self_owned Query 是虚构验收路径；请求改为同业务 submit/complete 和原当前授权范围查询，保留甲/乙/丙、当前授权交集、唯一参与人、零越权行与单次效果断言。
若现有 Query registration 不能证明逐行 self_owned 过滤，停止该验收行；不扩大 read grant 凑通过，不新增未批准的查询协议。
新冻结及 Agent 版本必须从服务读回后，才能配置精确 grant、运行映射和后继 Agent 绑定；旧发布/回执不得复用为新版本成功证据。

### 撤回/取消测试发现的消费者缺陷

本轮最初的浏览器测试中，撤回成功后业务状态仍为“处理中”。只读核对确认修订 14 已有 withdrawn/cancelled 终态，
Handle 的 withdraw/cancel 也分别声明“报修人撤回”“取消工单”outcome；两条 `task.action_executed` 状态映射均已存在。
因此不应再添加重复映射或用新冻结隐藏问题。`runtime/task_lifecycle.py` 的两动作分支未把 `action.outcome` 传入 transition，
导致 command.outcome=None；持久化虽追加 `task.action_executed`，但无法匹配冻结的 outcome。
该缺陷已在本地提交 `0de06b1` 修复，保留冻结 outcome 并补两动作回归；同修订 14 的新撤回、取消实例均已完成浏览器复验，业务/流程终态及单次效果证据见[本轮执行记录](WORKORDER-EXTENDED-QUALIFICATION-20261031.md)。旧失败实例和已结束实例保持原样，旧 hash 未重算，不重做已通过的修复路径。
本节保留已授权故障修复的定位和完成事实，不是新的产品状态定义审批；CLOSE-3 新冻结仅因独立 policy 引用仍须完成。

执行顺序：

1. 完成只读当前对象/约束/装载/安全稳定观察和本目标备份、兼容包准备；记录新增操作的审批清单。
2. Human 指定参与人并自行正常登录；验证 M 的独立管理权、甲/乙/丙身份与角色边界，先保留未授执行 grant 的拒绝证据。
3. M 从 B03 保存 disabled 定义、读历史、显式 enable、为七能力选 exact policy、提案并确认、新冻结；验证 transitive Role/version/hash。
4. 读回新版本后，由安全管理按已批准最小清单授必要 grant；不得给所有人管理员或更改既有旧版权限。
5. 甲 start/submit，乙 claim/dispatch submit/claim/complete，甲 query；真实 API/worker/Flowable逐步回执，效果一次；丙和错角色/范围/管理权无执行权负例。
6. 按新版本成功证据发布，同一 Agent 后继版本装配并消费；普通员工不需要 policy management/read。固定旧版定义、Role依赖、记录/查询hash不可漂移。
7. 新建专用测试实例做撤权/disable 两锁序、unknown/readback、重新启用不重放；不改旧完成单。并发/故障注入优先已有独立套件，目标最小拒绝路径补浏览器证据。
8. 执行经批准的兼容关闭/恢复检查，补窄屏/键盘/状态截图和 Human 视觉验收；最终精确制品原 gate、独审，分别记录已测、未测、限制。

## 6. D — 装载、备份与兼容关闭的具体边界

已有 schema 不重新安装；本 CR 不批准新增/补跑 migration、删表、恢复旧库、重建卷或修改 SQL guard。只读结构发现真实缺项时另列具体 CR。
已有两个 policy 开关配置不等于验收通过；新装载前冻结 API/Web/worker/私有 overlay 的安全摘要，确认在途/unknown及其归属，保存本目标当前备份及可恢复证据。
既有 `local_credential_server.py` 转发和私有 provider 适配保持；不得整树覆盖、丢失 rc2 索引差异、额外注入 RAGFlow env 或读出凭据。
请求批准的关闭演练仅限当前 manual：保留兼容 policy reader/guard，停止新创作与受影响的新准入；不回退到无法理解新引用的旧包，不动既有数据。
不能靠撤销全部角色/授权或恢复数据库模拟关闭。若实现开关影响所有业务，先列受影响业务、在途和窗口，经 Human 接受后再操作；否则仅做隔离演练并如实保留目标未跑项。
重新开启只允许后续新动作重新准入，不重放 failed/unknown；对已经 dispatching 的命令只观察/对账。
新版本的装配可切回仍兼容的既有 Agent 版本，旧/新实例各保持其原版本；不删除后继版本或回执。

## 7. 审批项目、验收与停止条件

可继续的独立准备：只读结构/配置投影、受限公开 GET 工具草案、白名单映射与保护清单、已授权独立测试、备份/回退操作方案、页面验收脚本；不需重做已过的核心创建发布路径。
A–D 范围已由 Human 明确批准，以下为获批范围及仍需具体提供的执行条件：

- A：接受 manual 为本次 CLOSE-3 目标及上述 S 证据方案；旧 S=FAIL、旧目标阻断不变。
- B：按[已批准三账号方案](CR-K01-TEST-ACCOUNTS-20261031.md)的精确甲/乙/丙、角色、资源和动作执行最小创建、grant 与 assignment；当前待管理入口恢复后创建，不再要求 Human 提供现成账号。
- C：接受同一工单流程替代采购示例，并授权原业务/Agent 后继版本配置、冻结、TEST发布/启用；对 Query 无越权行保留硬门。
- D：接受本目标备份/兼容关闭恢复窗口；若影响其他业务或存在未解释的在途/unknown，先停止该操作，不顺带处理旧业务。

最终关闭标准：CLOSE-1/2原证据可追溯；本目标真实登录/TLS、页面配置、精确 policy/Role/hash、正负授权、发布/Agent消费、单次效果、撤权/unknown、数据保留、兼容关闭及 Human验收都有对应证据；原门禁和独立审查仍保留。
全量现存基线失败精确列出，不改失败基线或删测试；全仓通过也不替代 Human 验收、RAGFlow 准入或 V1交付。
缺参与人/安全传输、未知状态/公开集合不完整、新权限/协议/结构需要超出批准范围时，只停止相应路径并报告；继续独立已授权检查。
批准后继续同一目标的准备与可独立验证项；不自动选择身份，不重启 S，不改旧历史状态。

### 历史人员盘点（已由三账号方案取代）

当时只读核对两个现存非管理员的公开平台标识；未读取账号、姓名、个人资料或凭据。此盘点原样保留为历史证据，不再用于选择参与人。

| 平台用户 ID | 当时的非敏感资格标签 | 当时待 Human 决定的事项 |
| --- | --- | --- |
| `7637bdc0-efef-4dcd-8bac-f28f2c928cda` | enabled；1 个 enabled 身份绑定；1 个 active Business Role；0 installation_admin allow | 是否参与、具体甲/乙/丙角色及本人实际登录 |
| `f957a94a-4b06-4db4-ad42-9e0d8068f872` | enabled；1 个 enabled 身份绑定；0 active Business Role；0 installation_admin allow | 是否参与、具体甲/乙/丙角色及本人实际登录 |

两个旧 ID 从未被选为甲乙，也不能证明第三名参与人存在。Human 随后明确没有可用账号，并批准三名专用测试身份及精确授权、保留供复验；当前执行以该补充方案为准，不接管这两名旧用户。
