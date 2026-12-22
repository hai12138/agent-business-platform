# CR-APPROVER-VISIBILITY：审批人能看到申请内容（变更请求，已批准）

依据：用户 2026-12-22 的决定“按照那个方向做，默认对审批人显示，不对审批人隐藏”。即：默认每个人工节点以只读方式显示它之前已填写的内容；
应用内不因“敏感 / 受限”分级对审批人隐藏。（补充规则，由实现者提出：敏感 / 受限字段的值永远不进入通知 / 微信文字——那是出域，不是应用内查看。）
本文只写相对路径。

## 已核实的缺陷

- 任务视图字段（`RuntimeQueries.fields`）只在 `ui.visible and (not ui.node_ids or 节点 ∈ ui.node_ids)` 时显示。设计器 / AI 把 `ui_fields.node_ids`
  当成“谁来填”（向导里叫“需要的资料”），审批节点因此什么都看不到（线上采购流程的审批节点 0 个字段）。
- `own_nodes` 字段范围（没有 `business_subject_policies` 时的默认）用 `visible_own_field_ids` = 自己处理过的节点的“可编辑字段”（申请人加上发起字段）。
  CR-DATA-QA-001 §4A.3 的本意是“处理过的节点上*可见*的字段”。没有可编辑字段的审批人处理前后都看不到任何字段；时间线与附件的可见性同样被过滤。
- 智能体对话里的动作卡片字段来自同一个任务交互。
- 通知文字只有 业务·节点 与流程编号前缀。

## 规则（第一阶段，已实现）

实现集中在 `runtime/visibility.py`，任务交互、实例详情、时间线、附件可见性共用。

定义（对实例 I）：
- `start_fields` = 蓝图字段中不在任何人工任务 `editable_field_ids` 里的字段（与现在相同）。
- 对节点 N 的任务 T：`upstream_nodes(T)` = I 中 `state == 'completed'` 且 `updated_at <= T.created_at` 的任务 X 的节点；
  `upstream_fields(T)` = `start_fields` ∪ `upstream_nodes(T)` 中各节点的 `editable_field_ids`。
- `shown_at(T)`：字段 f（界面项 u）显示，当且仅当 `u.visible` 且（`u.node_ids` 为空，或 `N ∈ u.node_ids`，或 f 是 N 的可编辑字段，
  或（f ∈ `upstream_fields(T)` 且不是 `u.restricted`））。只读规则不变（仅当 `u.editable`、f 是 N 的可编辑字段且来源为 PlatformOwned 才可编辑）。
- 新增 `UiField.restricted`（“仅限指定节点查看”）：默认 False，为 False 时不序列化（已存储的蓝图、版本快照和完整性哈希逐字节不变，有测试）；
  `restricted=True` 必须带非空 `node_ids`。
- `own_nodes`（实例详情字段、附件可见性、时间线）对用户 U：相关任务 R = U 实际处理过的任务（与 `handled_nodes` 的参与人 / 受托人语义相同）
  ∪ U 是候选人的未结束任务。可见字段 = （U 是申请人 ⇒ `start_fields`）∪ ⋃_{T∈R} `shown_at(T)`。
  时间线：`node_id` 为空，或属于 节点(R) ∪ ⋃ `upstream_nodes(T)` 的事件。附件：本人上传，或其用途字段在可见字段里。
- `all_nodes` 与全租户管理员：不变。

## 已知的不一致（本 CR 不处理）

数据问答 / 流程分析的投影与节点视图不变，仍按旧的“自己节点的可编辑字段”范围，这与 CR-DATA-QA-001 的“一处规则两处生效”存在差异，另行决定。

## 阶段

1. 可见性规则（本阶段）。2. 摘要（`summary_field_ids`、任务与通知里的摘要）。3. 界面与设计（任务详情、侧栏、对话卡片、向导与字段编辑、AI 设计指引）。

## 测试（第一阶段）

- `tests/test_runtime_visibility.py`：三节点流程（提交 → 审批 1 → 审批 2）的字段集合、受限字段、在本节点可编辑但只列给别的节点的字段、
  申请人看不到之后才填写的内容（退回重做后能看到）、未结束任务的候选人的字段与时间线节点、他人完成后原候选人不再相关、已处理人继续可见、
  `restricted` 的校验与“为 False 时不序列化”、蓝图快照哈希不变。
- 实例详情、时间线、附件与任务交互的 PostgreSQL 测试沿用并更新（见提交说明里列出的断言变更）。

## 第二阶段：摘要（已实现）

- 蓝图顶层新增 `summary_field_ids`（最多 3 个、必须是已存在且不重复的字段；为空时不序列化，已存储蓝图与哈希不变，有测试）。
  有效摘要字段 = 已配置的；否则回退为 `ui_fields` 顺序里前 ≤3 个满足“发起字段、必填、可见、未受限、标量类型（不含文件）”的字段。
- 应用内：`RuntimeSummary.summary_items`（任务交互、实例详情）= 有值且读者看得到的有效摘要字段；`HumanTask.summary`（`applicant_name` + `items`）
  只在 `/human-tasks` 与智能体“我的待办”（`with_summary=True`）的**未结束**任务行上出现，按实例缓存实例、蓝图与任务清单；已结束的任务没有摘要；内部清单不计算。
- 通知（新待办 / 即将超时 / 已超时，微信 / ClawBot 沿用同一条消息文字）：`【新待办】业务·节点｜申请人 X｜标签：值；…（流程编号 8 位）`，
  只含该任务节点可见的摘要字段，**排除 Sensitive / Restricted 字段**，每个值最多 40 个字符（超出用“…”），摘要部分总长最多 200 个字符；
  业务、节点与流程编号从不被截断；读取失败时退回原来的固定文字。通知表没有长度限制，微信按 2000 字分段发送，因此无需额外截断。
- 测试：`tests/test_runtime_summary.py`、`tests/test_subjects_flow_postgres.py`（真实 PostgreSQL：行摘要只在要求时出现、已结束任务无摘要）。
