# CR-KNOWLEDGE-EMBEDDING-ORIGIN：结果未知的嵌入不再永久阻止同一文本被重新处理（变更请求，已批准）

依据：用户 2026-12-16 报告“上传文档一直处理中，进度百分比一直没有显示，是不是这里的向量化有问题”，并要求修复后升级。
Human-approved 2026-12-16。本文只写相对路径。

## 问题

- `content/execution_repository.py::embedding_origin` 与触发器 `retain_embedding_origin` 让同一输入（引擎、模型、请求摘要）的第一条嵌入派发永久成为“来源”，
  即使其结果为 `unknown`。
- 之后的命令再处理同一文本时，`reuse_embedding` 因来源未成功而在任何预留、认领与派发之前拒绝（`knowledge_dispatch_unknown`），
  知识引擎收到 503 `content_provider_unknown`。同一文档因此永远无法完成向量化。

## 变更（迁移 0166）

- 来源只取同一输入最早一次**成功**的派发；`unknown` 或失败的派发不再是来源。
- `retain_embedding_origin` 改为 `ON CONFLICT DO NOTHING`，允许后续命令的派发与旧的未知派发并存。
- 行为：
  - 同一命令内，结果未知的输入仍然绝不重发；
  - 后续命令（即用户显式“重新处理”）会以自己的认领与计费重新发送该文本；
  - 已成功的派发被后续命令复用，不再计费。
- 日志：`tools/deploy/serve_container.py::configure_logging` 让平台告警进入 `docker logs`；
  嵌入转发记录 `knowledge_embedding_refused`、`knowledge_embedding_outcome_unknown` 与 `embedding_gateway_failure`，只含代码与类名。
- 启动时在后台预先导入 LiteLLM（`gateway.warm_up()`），避免重启后第一次模型调用承担导入耗时。

## 已知限制

- 用户“重新处理”一份此前结果未知的文档时，若前一次请求实际已被模型服务执行，会产生第二次计费。
