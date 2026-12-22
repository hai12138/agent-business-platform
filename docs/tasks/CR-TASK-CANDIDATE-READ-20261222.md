# CR-TASK-CANDIDATE-READ：未结束任务的当前候选人可以只读查看实例（变更请求，已批准）

依据：用户 2026-12-22 的决定“候选人可看工单（推荐）”。本文只写相对路径。

## 问题（线上已核实）

采购实例停在节点 `task_plan_approve`，其任务状态为 `unclaimed`，`candidate_ids` 只有一位审批人，没有参与人记录。
他收到节点通知，点“查看工单”进入 `/runtime/<实例>` → `GET /v1/business-instances/{id}/detail` 返回 403 `no_matching_allow`。
原因：`RuntimeAuthorization.require_instance_read`（`runtime/authorization.py`）的 `participant_ids` 来自
`PostgresRuntimeRepository.instance_participants`（申请人 + 实际处理人，刻意“不含候选人”），而隐含的
`process_participant` 读取授权（`authorization/service.py` 的 `_participation_grant`）要求主体在 `participant_ids` 里。

## 已定规则

- **未结束任务的当前候选人可以只读查看该实例**（详情、时间线、附件的读取与列表）。任务完成或取消后（或改派给他人后），候选人失去这项访问，
  除非他本来就是实际参与人（申请人、处理人、受托人、加签人）。
- 通知里的“查看工单”（站内通知铃铛和 SLA 到期提醒）不进入管理员的运行监控 `/runtime/<id>`，见下面“通知链接改为打开智能体页面的工单”。

## 实现

- `PostgresRuntimeRepository.instance_open_candidates(instance_id)`：未完成、未取消的任务的 `candidate_ids` 去重排序。
  `instance_participants` 不变（候选人仍不在其中）。
- `require_instance_read`：`participant_ids` = 参与人 ∪ 未结束任务的候选人（对没有该方法的替身仍兼容）。详情与时间线都走这里。
- `content/instance_attachment_service.py` 的 `context()`：`read` 用 参与人 ∪ 候选人；`attach` / `detach` 等写操作仍只用 `instance_participants`，
  所以候选人可以读、列附件，但不能上传或移除。
- 前端：`notificationLinks` 的实例链接对非手机一律为 `/my-work/instances/<id>`（无实例时 `/my-work`）；`SlaInbox` 接收链接生成函数，由铃铛传入同一个。

## 没有改变

流程分析等使用的“参与人”规则；`_require_visible`、`field_scope`、`handled_nodes`、`visible_own_fields`；任何写操作的授权；
候选人以外的人、已完成或已取消任务的原候选人仍被拒绝。

## 已知限制

没有配置 `business_subject_policies` 时，字段范围默认为 `own_nodes`：审批节点上没有可编辑或可见字段的审批人（无论是候选人还是处理人）
在详情页仍看不到任何表单字段。要让审批人看到申请内容，需要为他们配置“业务数据权限”规则，字段范围选“全部节点”。

## 测试

- `tests/test_subjects_flow_postgres.py`（真实 PostgreSQL）：未领取任务的候选人能读详情和时间线，非候选人被拒；
  他人领取并完成后原候选人被拒；`instance_participants` 仍不含候选人；`instance_open_candidates` 与候选人一致，结束后为空。
- `tests/test_instance_attachments.py`：候选人对附件的读使用参与人 ∪ 候选人，写（attach）只使用参与人。
- 前端：`EntryConsistency.test.ts`（链接 URL、SLA 收件箱使用同一链接）。

## 补充：通知链接改为打开智能体页面的工单

`/my-work/instances/<id>` 已是被弃用的页面，不再作为通知的目标。
- 新接口 `GET /v1/release-center/work-agent?instance_id=<id>&channel=web|h5` → `{"agent_id": <uuid>|null}`（`release_governance/api.py` + `routing.py` 的
  `ReleasedConversationService.work_agent`，已在 `authorization/http.py` 与 `/my-agents` 一样按精确路由放行）：只允许人类调用；读取实例（不存在 404），
  用 `require_instance_read` 校验当前读取权限（未结束任务的候选人可通过，其他人 403）；候选智能体就是 `my_agents(channel)` 对该调用者返回的智能体（顺序不变），
  取其冻结版本里装配的能力的 `(business_id, business_version_id)` 与实例一致的第一个，没有则返回 null。
- 前端：站内通知铃铛的节点通知、完成通知和 SLA 到期提醒的“查看工单”改为点击时解析智能体，然后 `navigate(agentPageHref(智能体, 渠道, {task}))`
  （桌面 `/portal?agent=..&task=..`，手机 `/h5?...`；完成通知没有任务编号则不带 task）；解析期间按钮禁用；找不到智能体或失败时在弹窗里显示提示，不跳转。
  `notificationLinks` 只保留定时任务通知的 `conversation` 链接。
- `PublishedAgentPage`：`?task=` 指向的任务不在首批加载的任务里时，直接用有授权的 `interaction` 读取并加入列表和视图，读取失败则保持原样。
