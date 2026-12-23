# CR-AGENT-MY-TASKS：智能体可以列出提问人的待办（能力补齐，已批准）

依据：用户 2026-12-23“待办查询按你的建议进行修复吧”。本文只写相对路径。

## 原因（线上核实，真实模型）

- 问“需要我处理的工作有什么”：定向查询只能按 `target_id` 或关键词取一条，没有“列出”的办法；模型先空参调用被拒，再用关键词“我”查找，扫描 164 条命中 0，回答自相矛盾。
- 问“这个采购的申请内容是什么”：本人只有一条待办，模型仍反问是哪一条。

## 规则

见 `contracts/conversation.v1.md`“待办列表工具”。实现：`agent/my_tasks.py`（一个读取方法，只用运行时查询，按本人权限读取），
`runtime/tasks.py::handler_ids`（与提醒共用的判定），`agent/agent_session_worker.py`（固定工具清单每轮只构造一次，供哈希、模型声明、宿主与分发共用），
迁移 `0176_session_list_my_tasks_calls`（保留记录时拒绝下行；原有工具名全部保留）。

- 提示词只说明怎么取数，不含业务规则。
- 退回原因按 CR-MODEL-FIELD-UNMASK-20261223 进入模型（提问人在页面上本来就看得到）；动作投影与能力结果不变。
- `查询目标` 只加入本轮对应查询工具可接受的目标，调用时仍按原有授权重新检查；不给出任何工具都不接受的编号。

## 已知限制

能力层只包含本轮有可投影对象的能力：提问人在某智能体范围内完全没有任何可见实例、待办或可发起流程时，本工具不提供。

## 验证

`tests/test_agent_my_tasks.py`、`test_return_reason_postgres.py`、`test_agent_session_worker_postgres.py`、
`test_session_list_my_tasks_migration_postgres.py`（全量迁移链建库后 0176 升 / 降 / 升）。本机没有可用的真实模型，未做真实模型问答验证。
