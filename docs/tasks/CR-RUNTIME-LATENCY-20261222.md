# CR-RUNTIME-LATENCY：发布页回复慢与回复文字“消失再出现”（缺陷修复）

依据：用户 2026-12-22 反馈已发布网页的智能体“回复很慢”，且回复文字流出后气泡又变回“智能体正在思考…”再过一会才出现最终回复。
对线上采购业务智能体（修订 22）用 py-spy 对 worker 采样，结论如下。本文只写相对路径。

## 原因与实测数字

1. **知识库 PDF 每轮都重新抽取文字（每轮约 6.6 秒 × 2）**：`agent/router.py` 的 `prepare()` 经
   `conversation.get → entry.require_entry → entry._context → knowledge.validate`（约 253 行）和 264 行的
   `knowledge.validate`，两次调用 `content/published_knowledge.py` 的 `PlatformPublishedKnowledge.read()`；它下载原文后调用
   `extract_document`（pypdf 抽取同一个不可变的已发布 PDF），而且在平台事务里进行（持有全局 `platform_access.state` 安全闩，
   其他进程的事务被挡住）。
2. **每轮对全部 818 个历史任务逐个鉴权（约 15 秒）**：`router._tasks()`（任务动作能力）经 `RuntimeQueries.my_work` →
   `list_tasks(business_id=…)` 取回该业务的全部任务（线上 818 个：613 已完成、204 已取消、1 个未领取），再逐个
   `_read_task_once` 鉴权；已完成/已取消的任务不可能产生可执行动作。
3. **回复文字在 `step_end` 时被清空**：`data/turn-stream.ts` 的 `applyEvent` 在 `step_end` 把 `text` 置空，
   最后一步流完文字后预览变空，`PublishedAgentPage` 显示 `ThinkingDots`，直到 `turn_end` 与会话视图到达。

## 修复

- A：`content/extraction.py` 新增进程内、线程安全、有界（32 条）的 LRU `extract_document_cached`（以 文件编号、sha256、
  字节数、媒体类型、文件名 为键）。每次调用仍先做长度和 sha256 完整性检查（原文变了仍抛 `document_original_changed`），
  只缓存成功结果。这是按内容寻址的“推导缓存”，不是授权缓存：`published_knowledge.read` 每次仍下载并执行全部授权检查，
  只有纯文字抽取被缓存。只用于 `published_knowledge.read`，其他 `extract_document` 调用方不变。测试可用
  `clear_extraction_cache()` 清空。
- B：`list_tasks(..., open_only=False)` 增加 `open_only` 时在选 id 的 SQL 里排除 `completed`、`cancelled`（按 `t.id` 的键集分页不变）；
  `RuntimeQueries.my_work(..., open_only=False)` 透传（实例路径的记忆快捷方式仅在 `open_only` 为假时使用）；
  `router._tasks` 改用独立的清单键 `("open_work", business_id)` 并传 `open_only=True`。任务**查询**用的 `("work", business_id)` 清单
  （可能合理地展示已结束任务）与 `prefetch_instance_tasks` 不变。
- C：预览状态增加 `settled` 标记：`step_end` 保留 `text`，置 `settled: true, thinking: false`；之后的 `text` 事件在 `settled`
  时替换文字，否则追加；`thinking` 仍为 `state.text === ''`，因此保留文字时不再出现思考圆点。`turn_end` 不变。

## 未改动

模型生成本身的耗时；查询目标所需的实例清单（约 2.5 秒）；全局安全闩的设计。

## 测试

- 后端：`tests/test_agent_published_knowledge.py`（同一原文只抽取一次但每次下载并授权、另一份原文重新抽取、缓存命中不掩盖被改动的字节、
  失败不缓存且缓存有界）；`tests/test_runtime_aggregation.py`（真实 PostgreSQL：已完成任务在 `open_only` 清单中消失、完整清单仍含）；
  `tests/test_agent_router_listings.py`（动作清单只要未结束任务并与查询清单分开）。
- 前端：`src/data/turn-stream.test.ts`。
