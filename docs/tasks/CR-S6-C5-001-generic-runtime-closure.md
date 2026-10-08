# CR-S6-C5-001 — 通用插件运行闭环

状态：**APPROVED A1+A2+A3；实施中，C5 incomplete**。2026-10-08。
用户在主聊天明确问题“是否批准这三项变更？”后回答“批准”；协调任务传递了
原确认问题和用户原话，并明确要求 ARM 检查点后继续实施，不再等待新的授权。
批准范围仅为本文 A1+A2+A3：版本化插件契约、独立权限目录（不自动授予）、
平台 journal/Outbox 持久化和既有公开运行接线。不授权真实渠道发送、模型调用或新 grants。
实施记录：[C5 execution](S6-c5-runtime-implementation-20261008.md)。
不改变 S6 incomplete / S7 NOT_STARTED / Gate A NOT_PASSED / Gate B NOT_STARTED。
历史 Mac 恢复验证为 FAIL：既有 Runtime 超过原 180 秒门禁，详见
[恢复验证记录](V1-mac-resume-validation-20261008.md)。后续独立
[ARM 资格验证](V1-mac-arm-development-20261008.md)已通过全部 18 项真实 Runtime，
没有放宽上限；检查点 `f17b985`。完整日历资格仍 BLOCKED，批准不解除该门禁。
独立契约/权限/持久化实施继续；依赖未合格日历的冻结、激活和运行必须拒绝。

## 请求的决定及依据

请求一次审批 A1+A2+A3 的插件契约、独立权限、平台持久化和运行接线范围；
不要逐路由、逐字段拆分审批。审批不等于完整日历能力已经可用，不能跳过下面的日历门禁。
推荐先批准该有界范围，实施前明确记录选定的日历适配方案及其合格证据。
现有成熟 Flowable 仍负责所有计时和触发；不编写应用 scheduler、cron 解析器或替代引擎。

归属规则：[Execution Protocol](../baseline/EXECUTION_PROTOCOL.md) 要求在改变公共 Backend
Contract、权限、schema/migration、架构或依赖状态前准备 CR 并停止等待批准。
本次用户授权恢复工具链、隔离验证并优先核对 C5，同时明确保留上述 CR 规则。
正式执行计划已委托普通技术选择；此次新增独立权限和可信运行主体属于需要单独确认的安全权限范围，
因此具体 A1–A3 审批包保留该边界，不重新请求普通只读研究或测试授权。
这不是重新审批整个 S6，也不解除四份暂停 provider 草稿的保护。

当前证据：

- P0 [Product](../baseline/PRODUCT_BASELINE.md)、[Domain](../baseline/DOMAIN_MODEL.md)、
  [Architecture](../baseline/ARCHITECTURE_BASELINE.md)、[Tech Stack](../baseline/TECH_STACK.md)、
  [Dependency](../baseline/DEPENDENCY_BASELINE.md)、[V1 DoD](../baseline/V1_DOD.md)。
- [暂停交接](V1-pause-and-mac-handoff-20261006.md)、[正式执行计划](V1-reuse-first-execution-plan.md)
  R07–R09、[S6 完整计划](S6-complete-delivery-plan.md) C5；
  [既有页面结果](S6-plugin-page-evidence.md)只证明配置/依赖展示。
- `contracts/business-modeling.v1.md`：Operating Configuration 是描述，不能作为执行授权。
  `contracts/workflow-runtime.v1.md`：现有 duration timer 明确不隐含 Calendar、重复或边界策略。
  `business/domain.py` 已有 PluginConfiguration / Trigger / SlaConfiguration /
  NotificationConfiguration；`runtime/graph.py` 只编译声明的中间 duration timer。
- 2026-10-08 实际冻结镜像公开 REST 探针，证据
  `.local/mac-resume-20261008/c5-engine-feasibility.json`，脚本及失败/重试日志同目录。
  镜像/源提交不变，探针未接线平台 C5、未读引擎私表、未修改引擎配置。

## 已测可用能力与日历硬缺口

固定 Flowable 8.0.0 的现有 digest 支持以下已测公开 BPMN/REST 行为：

| 场景 | 实际结果及界限 |
| --- | --- |
| 非中断边界 Timer | 到期产生独立后续任务，原 Human Task 保留；不证明平台通知意图已存在 |
| 完成原 Task | 未到期边界 Timer 被取消，未产生通知后续任务 |
| suspend / activate | 暂停期间不继续；恢复保留原 dueDate，过期 occurrence 继续一次；不等于“暂停冻结 SLA 剩余时长” |
| `R2/PT2S` | 两次真实边界 occurrence，原 Task 仍在；不等于任意 Business trigger 去重 |
| 带偏移的 timeDate | DST 日期样本的绝对 due instant 正确；不等于 IANA 日历跨 DST 复发正确 |
| 自定义工作日历 | 精确 definition 启动返回 500，`Requested business calendar ... does not exist. Allowed calendars are [duration, dueDate, cycle].` |
| 每计划 `DSTZONE` | 精确 definition 启动返回 500，`Failed to parse cron expression: ... DSTZONE:America/New_York` |

官方固定源提交 `0779d68e5a3385b74d8acb8bc37901ff54513249` 的
`ProcessEngineConfigurationImpl.initBusinessCalendarManager()` 只注册 duration / dueDate / cycle。
官方源虽有 `AdvancedCycleBusinessCalendar`，其存在不证明当前镜像注册或公共 REST 可配置；
不能据此启用私有 Java seam。官方文件及 SHA-256 保留在本地 `flowable-official/`。

**完整工作日历仍 BLOCKED**：非工作日/节假日、独立 IANA 时区、DST 缺失/重复时间与
确定重放，均需要合格的成熟公共适配方案。暂停策略拟限定为已有实测的“保留绝对 dueDate，
恢复后一次核实/继续”，显式记录并验证；冻结剩余工作时长尚未实现，不将其推定为已批准需求。
不将 7×24 elapsed Timer 命名为工作时长 SLA，不静默丢弃时区，不把负向 500 当作能力通过。
R07 的普通技术研究可继续；安装/消费候选包、改变冻结镜像或引擎配置，需其精确门禁/CR。
如无法在既定公开边界完成上述语义，报告具体缺口并停止该路径；本 CR 不降低原 C5 验收要求。

### 只读成熟方案比较：尚未选型或准入

以下仅为 R07 研究候选，没有安装、执行候选代码、改变 lock 或冻结依赖状态：

| 候选（官方固定元数据） | 可复用责任 | 尚不能宣称满足的条件 |
| --- | --- | --- |
| [Workalendar 17.0.0](https://pypi.org/project/workalendar/17.0.0/)；[官方 API](https://workalendar.github.io/workalendar/basic.html) | 日级 working-day 增量、假日集合 | 工作时段/DST/暂停时长不是该 API 的完整语义；官方提醒部分日历可能过时；Python 3.12.7 实测和国家年份覆盖未完成 |
| [holidays 0.105](https://pypi.org/project/holidays/0.105/)；[官方 API](https://holidays.readthedocs.io/en/latest/api/) | 国家/地区假日、补班、working-day 判断 | 日级事实不能替代工作时段计算或 Flowable 调度；精确版本地区数据、历史规则、授权范围仍需资格 |
| [BusinessTimeDelta 1.0.1](https://pypi.org/project/businesstimedelta/1.0.1/)；[官方项目](https://github.com/seppemans/businesstimedelta) | 宣称工作时段、假日和 pytz timezone 运算 | 2019 发布、metadata 仅列 Python 至 3.7，pytz/holidays 未约束；3.12.7、DST gap/fold、有限输入终止与维护资格未证明 |

PyPI 固定版本元数据及 artifact SHA-256 保留在 `.local/mac-resume-20261008/calendar-research/`。
官方 GitHub API source-commit 读取返回原始 `curl: (56) The requested URL returned error: 403`，
没有猜测完整源码提交，没有修改网络或安全设置。可访问官方文档并不补齐源码/许可证/行为门禁。
后续方向是资格充分的日历运算组件产出精确时间，交给现有 Flowable 公共 Timer 执行；
绝不以自行实现规则引擎或应用调度器填补 gap。未选定可满足全部支持矩阵的组件组合前不实施依赖路径。

## A1 — 类型化、精确版本和公共契约

拟新增平台 `generic-plugin-runtime.v1` 契约及显式 opt-in Blueprint v5；旧 v1–v4 保持描述用途。
旧 wire、Frozen payload / integrity_hash、Agent 版本与 Instance 不回填、不重算、不自动升级。
新 v5 经既有 Human proposal / confirmation / freeze 过程写入 Business-owned 配置。

- Plugin Manifest：稳定 ID、不可变版本、有限机制类型、closed 参数 schema、支持的
  timer/calendar 语义、精确依赖、版本能力和资格证据；不能上传代码、脚本或任意表达式。
  Manifest 的 Published 不代表执行授权；Disabled 的当前可用性与历史版本分开。
- Calendar 引用必须解析到已合格的不可变规则与 timezone-data 身份；未合格即拒绝冻结/激活，
  不以假资源、系统默认时区或 mutable latest 代替。正向资格签发 seam 要有真实所有者。
- SLA 固定 Business Version / node / occurrence / Calendar / policy；明确 elapsed 与工作时长、
  interrupting / non-interrupting、取消和暂停语义。首个有界执行矩阵采用非中断提示及保留 dueDate
  的暂停策略；冻结剩余时长或未合格 interruption 配置明确拒绝，不改变原 Task authority。
- Trigger 使用受信平台事件或合格引擎计划；固定源、事件版本、Business/deployment、
  Service Identity 及既有 Business Start mapping。外部原始事件不能直接创建实例。
- Notification 只创建关联原 Task/Instance 的持久化意图，记录当前允许的目标和精确渠道引用。
  禁止把排队、blocked、尝试或 HTTP 回执标成实际送达；没有外部渠道执行器。

拟定公共 HTTP 集合（全部为提案，不是已存在 API）：

- `/v1/plugin-manifests`：read / create；`/{id}/revisions`：revision-bound update；
  `/{id}/versions`：显式发布已验证不可变版本；`/{id}/availability`：当前禁用。
- `/v1/businesses/{id}/plugin-runtime`：读取精确配置和资格；显式 `activate` 固定已有
  Frozen Version/deployment/配置 digest，创建独立运行命令；不发布 Business 或 grants。
- `/v1/business-instances/{id}/plugin-occurrences`、`/notification-intents`：当前授权的事实投影；
  `/{occurrence}/commands`：有界 suspend / resume / reconcile，expected_revision + idempotency_key。
  不提供任意 timer execution、任意引擎 ID、任意渠道地址或消息重发接口。

所有命令 closed DTO、服务端 actor、当前授权、父子身份校验、409 冲突、durable receipt /
unknown 核实；OpenAPI/客户端及旧调用方矩阵一并更新。独立版本化读取不改变旧 readiness 响应。
交接提出的 readiness dependency identity 可选富化暂不混入本包；缺乏逐项身份时继续诚实显示。

## A2 — 独立权限和可信运行主体

拟新增有限目录，审批后再落入 access catalog；**ADMIN_ACTIONS/bootstrap 不变、不自动授予**：

- Platform `plugin_manifest/read,create,update,publish,disable`：各自独立 Human 授权。
- Business `plugin_runtime/read,activate,suspend,resume,reconcile`：按存储的 Business / Version /
  TEST / Data Scope 限定。activate 与 workflow_deployment/deploy、Business execute 分开。
- Business `notification_intent/read`：读取原 Instance/Task 的交集，不自动获得 Task action。
- Worker 必须为明确已存在/单独治理的 Service Identity；执行时交集精确版本的当前
  Business permission、插件资格/可用性、原 Runtime authority、egress 和条件规则。
  Worker 不代表 Human 完成任务，不从 manifest 或 prompt 推导权限。

授权在命令接受、Outbox dispatch、引擎写入/后续实例启动和公开结果暴露前重新检查。
重放、unknown 查询和旧版本也不能保留已撤销权限。跨 Business / Environment / Version、
disabled 资源、失效日历、缺失事实均拒绝；Platform 管理员不自动成为 Business approver。
外部渠道/真实模型、秘密解析、收费、新 provider 协议均不包含于此次审批。

## A3 — 平台 journal、执行与兼容

拟新增独立 `platform_plugins` schema，当前迁移队列结束于 0057，候选 0058；
实施时先重新核验编号，不改既有迁移或引擎私表。
包含 Manifest revision/version 与精确依赖、immutable execution envelope、occurrence、
SLA 事实/取消、通知意图、attempt/receipt/unknown 和自有 Outbox producer。
immutable 事实与可变投影/交付状态分开，重用现有持久化 Outbox/Inbox 与租约/CAS/fence。

- 唯一键至少关联 deployment + exact version + node/trigger + engine/source occurrence；
  并发/迟到/重复观察不生成第二个 Task/意图。幂等范围不以 event name 或 Task 名称替代身份。
- 事务先固定命令/源 occurrence、确切输入与 Outbox；任何引擎写入只由现有 adapter/worker
  的公开 seam 执行。Flowable 调度/执行，平台轮询只是有界观察与 reconciliation。
- 一次写入丢回执进入 unknown，通过确切 definition / Instance / occurrence / command 标记核实；
  未核实不得重试产生外部副作用。补偿/实际通知发送另有独立授权。
- 通知 `queued/blocked` 是本地意图事实；`attempting/failed/outcome_unknown/delivered` 等外部
  状态只有渠道门禁批准的真实执行和可信收据才可产生。本包不会虚构这些正向证据。
- 旧部署与 Instance 保持原版本与原无 C5 行为；新 opt-in 独立发布/装配。
  当前撤权阻止下一操作而不删除历史，不以引擎任务完成直接推断 Business Status。

前端只复用正式 B12/B18、现有 Business/runtime/shared My Work 上下文及 typed Interaction。
不增全局 Plugin sidebar、新 CTA、任意 CRUD、Agent-owned SLA 编辑或 Figma 修改。
若正式上下文不能表达新操作，停止并提出对应 UI 决定，不能把提案当作已获 Figma 权限。

## 一次完成的验证与退出条件

审批后任务记录先固化 A1–A3 精确契约、支持矩阵、calendar adapter 资格及所有者，再实施。
必须验证两份实质不同纯配置 Business 使用同一机制，并覆盖：

1. 真实固定 Flowable + 独立 PG + HTTP + 生产 UI Web/H5，精确版本/依赖和当前权限。
2. 可信事件/计划 occurrence、SLA 到期/取消、通知意图与原 Task/Instance 关联；没有外部发送。
3. 完整已声明日历支持矩阵：DST gap/fold、非工作日/假日、暂停/恢复、历史规则与确定重放。
4. 重启、重复/并发、迟到事件、撤权、跨 Business/Service Identity 拒绝、unknown 先查再试。
5. 旧 v1–v4 wire / Frozen hash 往返一致、旧实例不漂移；完整适用回归、browser/视觉证据、
   baseline/workflow/权限/迁移/备份恢复检查，explicit paths 本地 checkpoint。

任何必需日历能力未合格，或只有注册/展示而无执行闭环，**C5 保持 incomplete**。
禁止以局部 runtime/metadata PASS 宣称 C5/S6/V1 完成；真实 SSO、渠道、模型与人工视觉另行验收。

## 回退及不批准方案

回退停止新 opt-in 激活与本包 future-only subscription，暂停新 Worker，保留所有版本、
命令、Outbox、occurrence、Task 和意图；按确切引擎映射核实未决状态。
不 reset/drop schema、不撤销未知外部效果、不改旧路由或恢复 grants。
仅在独立 disposable 测试库验证严格受限 down，未知依赖必须拒绝。

不批准 A1–A3：保留当前源码/契约与本次真实可行性证据，C5 执行保持 blocked；
继续只读成熟日历方案比较，不安装/消费未准入包、不实施新权限或迁移。
本包不授权 push/PR、PROD、真实 SSO 配置、收费或真实模型/通知发送。

## 当前有界实施检查点

2026-10-08 完成独立 Manifest 治理 journal/Outbox/API 小闭环，验证结果为
PASS_WITH_LIMITATIONS；42 项新测试与 214 项受影响回归通过，迁移原子性、授权负例、
幂等/恢复和新目标备份恢复有证据。详见本任务实施记录。此检查点不提供 Blueprint v5、
Calendar 正向签发、Runtime 激活/occurrence、通知意图或渠道发送；本文完整 A1–A3
Runtime 验收仍未完成。既有日历硬缺口、C5/S6 incomplete 与 Gate A/B 状态不变。

后续独立 [v5 authoring](S6-v5-plugin-authoring-20261008.md) 已按批准 A1 接线
closed 草稿、Human 提案/确认、精确依赖和 typed client；旧 v1–v4 不升级。
该有界检查点仍不提供资格签发、v5 freeze/activation 或 occurrence/通知执行。
当前日历复核纠正与未就绪差异包见 CR-S6-C5-002；暂不引入 Ruby、不重批普通研究。
