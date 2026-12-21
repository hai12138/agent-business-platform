# CR-LIVE-TEST-FIXES：1.2.33/1.2.34 线上实测问题修复（变更请求，已批准）

依据：用户 2026-12-21：“完成剩余的测试……完成后清理测试容器；测试完成后对问题进行修复”。
线上实测使用服务器本地 Qwen4-35B 模型，临时数据源、数据集、问数模型、智能体与知识库。本文只写相对路径。

## 实测发现

1. **知识库文档删除在容器部署中总是“知识引擎中的删除未完成”**：平台到知识引擎的内部 TLS 入口只放行读取、检索与上传，
   不放行删除单个文档的 `DELETE /api/v1/datasets/{id}/documents`（返回 `rc2_edge_denied`）。文档已不被检索，但引擎里仍保留。
2. **只有问数模型的智能体，发布前检查第 ② 行提示“该智能体没有查询能力，无法生成发布证据”**：发布前检查只认业务查询能力的
   测试证据，不认问数测试；问数测试只能在“手动调试与高级操作”里运行和启用。
3. **AI 起草的示例问到没有数据的年份**：起草时模型不知道数据覆盖的时间段，生成了“2025 年……”的示例，而测试数据只有 2026 年，
   问数测试因“查询没有返回数据”只通过 4/5。
4. **自动测试的一条正例“平均折扣率是多少？”判为未通过**：已发布的问数模型没有折扣类指标（数据源字段白名单不含折扣列），
   路由正确地没有选中问数。问题在于模型生成测试用例时编造了模型不提供的指标。
5. **知识检索结果里的 `ALERT:`**：复查确认页面与接口内容中没有该文字，是测试浏览器读取提示区域时加的标记，不是产品问题。
6. **测试数据无法清理**：页面上数据源不能停用（后端已有停用接口），数据集、问数模型、数据源凭据没有删除或停用；
   数据源的“停用与删除影响”不统计引用它的数据集。

## 变更内容

1. 知识引擎内部入口放行删除单个文档，且只放行与平台传输层相同的一种形态（`{"ids":["<一个文档>"]}`）；其他删除仍拒绝。
2. 发布前检查识别问数模型：有问数模型时，第 ② 行以问数测试为证据（同时有业务查询能力时两者都要通过，先生成业务证据）；
   “一键生成”运行问数测试；“启用测试入口”带问数证据启用。判定规则沿用服务器的问数证据校验。
3. AI 起草问数模型时，每个同步型数据集附带其时间字段已落库数据的首末日期（`time_span`，唯一的统计信息）；
   示例的时间段与数据覆盖时间段完全不重叠时，该示例判为无效并说明原因。
4. 生成自动测试用例的提示词升级为 `routing-case-prompt/3`，在原文后追加：
   “For a capability of kind data_qa, a positive may ask only for the metrics, dimensions and synonyms its description
   lists; never ask for a metric or field it does not list.”

5. 测试数据可以清理：数据源页面增加“停用数据源”（调用已有的停用接口）；页面录入的数据源凭据可以停用
   （迁移 0173：`credentials.disabled_at` 与 `disabled` 事件；停用后不再解析、列出或显示）；数据集可以归档
   （被问数模型草稿或版本引用时拒绝，归档时暂停同步，已同步数据保留）。问数模型与业务目前没有删除或归档，
   属于平台现有范围，本次不改。
6. `abp backup` / `abp restore` 在分析库存在时一并备份与恢复 `platform_analytics`（1.2.33 起存在）。
7. 智能体概览页的“查看模型策略”指向不存在的页面，改为“查看模型设置”并打开装配页。

## 验证

- 后端：`tests/test_rc2_local_edge.py`、`tests/test_dataqa_evaluation.py`、`tests/test_routing_case_unit.py`、
  `tests/test_source_credentials.py`（停用）、`tests/test_datasets.py`（归档）；
  `ExternalStorage.time_span` 用本地 PostgreSQL 实测。
- 前端：`src/data/pre-release-check.test.ts` 等相关测试、类型检查。
- 上线后在服务器复测：删除知识库文档、只有问数模型的智能体走发布前检查、AI 起草示例时间段。

## 补充：按人员 / 部门保存测试入口被数据库拒绝（迁移 0174）

- 现象：智能体“配置测试入口”选“按人员 / 部门”（`policy.access.kind = subjects`）保存返回 503，服务端日志
  `CheckViolation: runtime configuration selectors incomplete`，出自提交时的延迟约束触发器函数
  `platform_agent.runtime_subjects_complete()`。
- 原因：0032 里该函数只接受 `users` 和 `business_roles` 两种访问方式；`subjects` 是后来加的（35ccd53b），
  仓库层正确地不为它写访问选择行（人员 / 部门只在修订载荷里），但数据库函数没有跟着放宽，所以每次保存都被拒绝。
- 修复：迁移 `0174_runtime_entry_subjects_selector`（含 down）重新定义该函数，在访问条件里增加第三个分支：
  `subjects` 且载荷里的 subjects 数组非空、没有 access_user / access_role 行；受众部分不变，其他函数不动。
  down 恢复 0032 的函数体。已登记到 `infra/local-acceptance/migrations.json`。
- 测试：`tests/test_agent_entry_integrity.py::test_a_configuration_selected_by_people_and_departments_is_stored_and_read_back`
  经真实仓库保存并读回 `subjects`；未应用 0174 时该测试以 `selectors incomplete` 失败。

## 补充：发布前检查跟随同页其他面板的变化；保存新配置后“一键生成”不再被旧申请卡住

- 现象一：智能体测试页的“发布前检查”只在加载、自己的按钮和 4 秒轮询（已知有任务在跑时）后刷新；同页的
  测试入口配置、手动测试、可用性、自动测试（路由评估）、问数测试写入了它依赖的状态却不通知它，要刷新页面才看到。
- 修复：新增 `data/agent-test-signal.ts`（按智能体版本的变化信号）。检查卡订阅本版本信号；入口配置保存/核对、
  手动测试被受理及到达终态、可用性启停与仅知识库启用、自动测试运行被受理/完成/人工判定、问数测试运行与启用成功后
  通知；检查卡自己的一键生成/启用成功后也通知，可用性卡和问数测试卡因此同步刷新。重新读取从不通知，
  可用性卡忽略自己发出的通知，避免循环和闪烁。
- 现象二：保存了新的测试入口配置修订后，点②“一键生成”提示“请使用原配置、原渠道和原测试输入核对同一申请……”，
  无法再生成证据。原因：会话存储里每个（用户、智能体版本）只留一个待核对信封；之前一次成功的生成已经带上
  claimId 和旧修订，`prepare()` 对此一律报冲突，而检查卡从不清理已确认的信封，提示也错误地说“请求标识已保留”。
- 修复：`settlePendingBeforeEvidence`——服务端已受理（有 claimId）的信封直接清除；无 claimId 的旧修订信封用
  `retainForNewConfiguration` 另存；同一配置的未决信封保持原样、沿用同一标识重试。“请求标识已保留”提示只在确有
  未决信封时附加。`agent-test-pending.ts` 的严格语义未改，手动测试表单未改。
