# CR-KNOWLEDGE-DOCUMENT-DELETE：删除知识库文档，立即不可检索并同步删除知识引擎中的文档（变更请求，已批准）

依据：用户 2026-12-16：“删除要同步到知识引擎：点删除后，文档立刻不能再被检索，知识引擎里也会真正删除。终止就不再处理了。等全部做完再升级”。
Human-approved 2026-12-16。本文只写相对路径。

## 变更

- **删除事实（迁移 0164）**：`platform_content.document_deletion`，每个（知识库、文件）一行。事实一经记录即不可改、不可删（触发器）；
  只有知识引擎一侧的结果列（`engine_state` pending/deleted/failed、`engine_code`、`attempts`）可以向前变化，`deleted` 不可回退。
- **立即不可检索**：`content/document_deletion.py::deleted_files` 在查询时生效，早于任何重新发布。覆盖的读取路径：
  `content/execution_retrieval.py::NormalKnowledgeRetrieval.advance`（智能体检索：请求只带未删除文档，返回的已删除文档分片一律丢弃，全部删除则不发引擎请求、返回无知识）、
  `content/ragflow_index.py::RagflowIndexService.retrieve`（引擎检索测试）、
  `content/published_knowledge.py::PlatformPublishedKnowledge.read`（原文引用，访客与对话共用）、
  `content/live_commands.py::LiveCommandService._retrieval_scope`（实时检索范围）。
- **知识引擎删除**：新的专用持久记录，而不是通用的处理/检索命令（后者要求预算、生成和嵌入配置，对一次纯引擎删除没有意义）。
  请求为 `DELETE /api/v1/datasets/{dataset_id}/documents`，请求体恰为 `{"ids":["<document_id>"]}`（RAGFlow v1.0.0-rc2；成功为 HTTP 200 且 code 0；“文档不存在”视为已删除）。
  `knowledge_engine/normal_rc2_transport.py::normal_request_allowed` 仅对这一种形状放行 DELETE（精确路径与请求体正则）；
  原有的有限资格传输（`rc2_transport.py`）不支持 DELETE。TLS、主机与地址规则沿用同一传输。
- **失败与重试**：引擎删除失败时，文档仍被排除，界面显示“知识引擎中的删除未完成”和“重试删除”（`POST /v1/knowledge-assets/{id}/documents/{file}/deletion/retry`，幂等，不自动重试）。
- **处理中的文档**：先把本次处理记为已终止（`stopped_by_user`），再删除。
- **审计**：`knowledge_document.delete` 与 `knowledge_document.engine_delete`（含结果）写入内容事件表；权限与更新知识库相同（`knowledge_asset` `update`）。
- **界面**：删除确认文案“删除后立即不再被检索，并从知识引擎中删除，无法恢复。”；允许删除最后一个文档；删除后知识库产生新的草稿修订并重新处理。
- 终止处理保持仅平台侧（不向引擎发停止请求）。

## 已知限制

- RAGFlow v1.0.0-rc2 删除接口的“文档不存在”返回文案未在真实引擎上核对；匹配规则为包含 document 且包含 not found / does not exist / don't own the document。
