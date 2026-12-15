# CR-ANALYST-SCHEMA-COMPACT：提示词里的输出模式只去掉分隔符空格，其余完全不变（变更请求，已批准）

依据：用户 2026-12-15：业务分析助手每次调用的系统消息都带完整输出模式（约 44,000 字符、约 12,970 个 token），要求“一定要确保云端的效果不缩水”；
评估“去掉自动生成的 title”（方案 A）与“只去掉分隔符空格”（方案 B）后，用户选择：“B”。用户 2026-12-15 同意实施。本文只写相对路径。

## 变更

- `apps/api/agent_platform_api/provider_execution/schema_prompt.py`：`schema_text(schema, compact=True)` 只把 JSON 分隔符写成 `,` 与 `:`（无空格），
  键顺序沿用 pydantic 的确定顺序，所有 `title`、`description`、枚举、约束、判别器原样保留。同一模式每次生成的文本逐字节相同（利于服务商前缀缓存命中）。
- 适用于所有工作负载（业务分析、意图分类、路由用例、指令修正、数据集分析、问数、分析模型、失败诊断），入口仍是 `gateway_transport._messages`。
- `tools/deploy/verify_model_reasoning.py --case analyst --schema full|compact` 保留，用于云端 A/B 对比。
- 取代 2026-12-15 早些时候提交的“去掉自动 title”实现（提交 0de1bd70 中的 `compact_schema`），该实现从未发布。

## 无损证明

测试断言 `json.loads(schema_text(schema)) == schema`、键顺序相同，并用 `jsonschema` 对一组合法与非法业务分析输出分别用完整与紧凑模式校验，结论一致。

## 度量（cl100k，仅模式文本）

| 工作负载 | 字符（前→后） | token（前→后） |
|---|---|---|
| 业务分析 | 44,426 → 40,666 | 12,970 → 9,539 |
| 意图分类 | 555 → 507 | 165 → 121 |
| 路由用例 | 918 → 848 | 257 → 193 |
| 指令修正 | 379 → 353 | 96 → 71 |
| 数据集分析 | 309 → 282 | 87 → 63 |
| 问数 | 567 → 516 | 168 → 123 |
| 分析模型 | 578 → 527 | 165 → 120 |
| 失败诊断 | 2,259 → 2,077 | 650 → 481 |

## 不变的内容

模式内容、提示词其余文字、解析与校验逻辑、授权与外发规则。

## 补充（2026-12-15，用户批准“做”）：人工任务动作的唯一性写进模式描述

`HumanTaskDefinition.actions` 的模式里新增一句 `description`：“Each action name may appear at most once in one task. Express approve and reject as the two actions approve and reject; never repeat the same action to model different outcomes.”
原因：校验器 `unique_actions` 要求同一任务里动作名不重复，但模式里没有说明，模型第一次生成时常常重复动作名而被拒绝。校验本身不变，只是让模型在提示词里看到这条规则。
影响：分析模式文本由 40,666 字符 / 9,539 token 增至 40,860 字符 / 9,575 token（cl100k，+36）。没有快照或黄金文件需要重新生成；相关模式、提示词与分流测试全部通过。
