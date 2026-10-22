# CR-DEMO-19-ANALYST-OUTPUT-001 — Analyst 输出上限与截断结果分类

Status: **APPROVED — implementation and deployment pending**.
Human 于 2026-10-22 在审阅停止报告后明确回复“批准 A+C”。方案 B（拆分多步提案）未采用。
批准不等于实现、真实模型表现或部署已通过。

## 原规则与原因

[`business-analyst-core.v2.md`](../../contracts/business-analyst-core.v2.md) 规定 Analyst
技术资源配置为：总时长 600 秒、空闲 120 秒、输出 32768 tokens，并要求不得悄悄降低这些值。
`provider_boundary.py` 要求 Analyst profile 的 `max_tokens` 必须严格等于 32768；
`configured_model.py` 按 32768 估算准入预留；固定 DSH bridge 对 maximum-reasoning profile
拒绝超过 32768 的配置。

2026-10-22 Human 用一个包含五个角色、两处退回、两条超时提醒和系统失败转人工的虚构业务测试。
同一会话三次调用都在约 150–158 秒得到 HTTP 200、完整 SSE、已上报用量和 `finish_reason=max_tokens`；
内容被截断，无法通过校验。DSH 因此给出 `invalid_content`，平台映射为 `provider_response_unproven`，
回执记为 `unknown`，Turn 由 Human 取消，草稿没有写入任何流程节点。
同一模型此前提案使用 18676–30967 输出 tokens，均在 32768 以内。推理 tokens 计入输出，
因此复杂业务在最高推理配置下会耗尽上限。证据仅限私有封闭枚举诊断与计数，未读取任何内容。

## 批准范围

**A：输出上限 32768 → 65536。**
- 仅修改 `business-analyst-max/1` profile 的输出 token 上限；总时长 600 秒、空闲 120 秒、
  上下文 128 KiB、最终内容 256 KiB、SSE wire 16 MiB 不变。
- 准入预留估算随之使用 65536；实际费用仍按真实上报用量计量。预留只是技术上限，不是用户额度。
- 固定 DSH bridge 中与 profile 对应的上限常量同步修改；bundle 必须由原构建脚本重建并重新登记哈希，
  不更换 Node/DSH 源码 pin、依赖或锁文件。
- 历史 32768 准入记录必须仍可读取和核对；新上限只用于新准入。

**C：完整截断改为明确失败。**
- 仅在以下条件同时成立时适用：DSH 回执 `dispatch_count=1`、`transport_state=complete`、
  `finish_reason=max_tokens`、`usage_state=reported`、用量在原有界限内且 `content_state=invalid`。
- 此时回执记为已计量完成，Turn 进入现有的结构化失败（`failed`），失败码为闭集新值
  `analyst_output_truncated`，不保留或展示任何模型文本，也不产生提案。页面提示“输出超长，请简化或分步描述”。
- 其它任何情况，包括用量缺失、传输不完整、HTTP 失败、授权变化、超出界限或非 `max_tokens` 的内容无效，
  保持原 `unknown`/`blocked` 规则：不重试、不重发、不改写历史回执。
- 既有 unknown 回执和已取消 Turn 不迁移、不重新分类。

## 不变与禁止

不改数据库结构、迁移或 SQL 守卫；新失败码使用 0074 已允许的 failure 对象。
不改账号、权限、计费价格、尝试次数（仍为 1）、自动重试（仍禁止）、DSH 网络边界、
工具禁用或 ADR 0002。不改 Figma、路由或其它 Agent profile。不放宽任何其它资源上限。

## 验证与执行

按 [DEMO-19 执行记录](DEMO-19-ANALYST-OUTPUT-20261022.md) 拆卡。修复先写失败测试；
保留所有原断言，32768 断言改写为新值时必须同时保留历史准入兼容测试。
固定 DSH 合成链验证 65536 上 wire 与 profile；合成 `max_tokens` 截断回执验证 C 的精确条件及全部负例。
原 gate 的 NEEDS_DECISION 仍须独立审查后再合入。

本批准不包含真实模型调用、API 重启或部署。部署需在全部卡合入后另行明确批准，
并使用原兼容回退制品流程。Human 自行发起的真实测试仍为单次、不自动重试。

## 回退

回退选择上一份 API/DSH 制品并恢复 32768；已记录的 65536 准入与 `analyst_output_truncated`
失败保留为历史事实，旧代码不解析时以既有失败显示为准。部署前须验证回退制品可读取这些新记录。
