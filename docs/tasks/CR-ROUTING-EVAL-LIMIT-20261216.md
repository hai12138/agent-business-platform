# CR-ROUTING-EVAL-LIMIT：智能体路由测试的用例上限从 50 条提高到 1000 条（变更请求，已批准）

依据：用户 2026-12-16：“提高到 1000 条”（测试评估 → 智能体路由测试）。Human-approved 2026-12-16。本文只写相对路径。

## 变更

- **一个测试集最多 1000 条**：`agent/routing_evaluation_domain.py::MAX_CASES = 1000`（请求、运行、结果、覆盖、追问、对话的 `case_index` 同步放宽）；
  网页端唯一常量 `data/routing-evaluation.ts::MAX_EVALUATION_CASES = 1000`，不再有分散的字面量。
- **数据库（迁移 0167，含 down）**：`platform_agent.routing_evaluation_runs` 的用例数检查由 1–50 改为 1–1000；
  `routing_evaluation_results / outbox / overrides / follow_ups / chat_turns` 的 `case_index` 上限由 49 改为 999（outbox 下限仍为 -1）。
  down 迁移在存在超过 50 条用例或索引超过 49 的记录时拒绝执行。没有触发器或函数引用 50/49。
- **一次模型调用的边界不变**：每次生成请求仍最多 50 条（每个能力 1–5 条正例、0–10 条反例，`MAX_CASES_PER_CALL = 50`）。
  这是因为每个生成请求对应一次持久的提供商调用和一条一次性占用（claim），数据库守卫按“一个请求一次调用”校验。
- **分批生成（网页端依次发起多个请求）**：`data/routing-case-generation.ts::planGenerationCalls` 把目标数量拆成多次调用，
  `generateInCalls` 依次执行（每次独立的请求、占用和计量），某次失败即停止、不自动重试，已生成的用例保留，并提示第几次调用失败；
  `mergeGeneratedCalls` 按话术去重，并按能力保留恰好所需的正例数和反例数。一次最多 200 次调用。
  界面显示“将调用 N 次业务分析模型”并要求确认费用。提示文案为“生成数量超过 1000 条上限…”。
- **请求体上限**：`POST /v1/agent-runtime-configurations/{id}/routing-evaluations` 的请求体上限由 1 MiB 提高到 8 MiB（其余路由不变）。
- **界面**：用例表与结果表每页 50 条并分页；进度沿用“已完成 N / 总数”。评估仍按顺序执行。

## 已知限制

- 反例多而正例少时，各次调用都至少写每个能力 1 条正例，多出的正例在合并时丢弃（会多花一些调用费用）。
- 1000 条评估的结果一次性读取，响应上限为 8 MiB。
