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
- 通知里的“查看工单”（站内通知铃铛和 SLA 到期提醒）进入个人工作页（桌面 `/my-work/instances/<id>`，手机 `/h5/instances/<id>`），不再进入管理员的运行监控 `/runtime/<id>`。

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
