# CR-AGENT-OPENAI-COMPATIBLE：智能体对话支持 OpenAI 兼容模型（变更请求，已批准）

依据：用户 2026-12-10 在“智能体对话只能调用 DeepSeek 官方接口”的两个方案中选择 1：“让智能体对话支持 OpenAI 兼容接口
（vLLM、Ollama、本地部署的 DeepSeek 等）”。继承 `CR-OFFLINE-DEPLOY-20261210.md`（内网模型地址、`--http`）。用户 2026-12-10 回复“批准”。本文只写相对路径。

## 1. 现状（2026-12-10 只读核查）

- 智能体会话（含知识问答、访客对话）的每一步由 DSH 子进程构造聊天请求。子进程无网络，请求经 IPC 交给平台，
  由平台注入密钥并发出（`services/dsh-gateway/agent-session/src/agent-host.ts`：`baseURL: 'https://api.deepseek.com'`
  只是子进程内的占位地址，子进程从不联网）。
- 平台侧只认 DeepSeek：
  - `provider_execution/dsh_session.py` `step_validator()` 要求 `configuration.deepseek`，并要求请求地址与模型地址都等于
    `https://api.deepseek.com/chat/completions`；`DshSessionStepTransport.run_claim()` 用 `deepseek` 的价格计费。
  - `provider_execution/dsh_transport.py` `_https_exchange()` 只走 HTTPS，固定路径 `/chat/completions`，价格有效期取自 `deepseek`。
- 其余环节已支持 `openai-compatible/1`：执行配置（`provider_boundary.py` 的 `agent-session/1`、`agent-intent-classification/1`
  允许该协议）、意图识别（`transport.py` `AdmittedHTTPStransport`，支持内网 http）、连接测试、批准与数据库守卫（迁移 0153）。
- 实测（1.0.4，`--http`，内网假模型）：连接测试通过、发布检查通过，智能体对话在会话步骤处失败
  （`provider_call_blocked` / `provider_configuration_invalid`），没有发出请求。

## 2. 方案

1. **DSH 子进程不变**：不重建锁定的 DSH 制品。子进程请求里的 `https://api.deepseek.com/chat/completions` 视为固定的
   “会话步骤帧地址”，只用于校验帧格式，不代表目的地。
2. **会话步骤校验按协议区分**（`dsh_session.py`）：
   - `deepseek-chat/1`：保持现有全部检查不变。
   - `openai-compatible/1` 且模型类型为 Chat：帧地址必须是上述固定地址；模型必须等于批准的模型；流式、`include_usage`、
     工具列表、消息形状、请求大小、`max_tokens` 上限与 DeepSeek 相同。发出前去掉 DeepSeek 专有字段 `thinking`，
     其余内容原样发送。
   - 其他协议仍拒绝。
3. **发送**（`dsh_transport.py` 的会话步骤路径）：价格与有效期取当前协议的聊天选项（`chat_options()`）；目的地为模型登记
   的根地址加 `/chat/completions`（已是完整地址时不再追加）；`location=local` 的 http 地址用固定地址的 HTTP 连接，
   其他用固定地址的 HTTPS 连接。地址解析与准入沿用 `resolve_destination()`（与连接测试相同的地址策略）。
4. **计量不变**：仍以模型返回的流式 `usage` 为准；没有 `usage` 时本轮结果记为未知、预留额度不释放。
5. **模型服务要求**（写入部署说明）：OpenAI 兼容的 `/chat/completions`，支持流式、`stream_options.include_usage`
   与函数调用（tools）。例如 vLLM 需开启工具调用（`--enable-auto-tool-choice` 及对应解析器）；Ollama 需使用支持工具调用的模型。
6. **阿里百炼**：对话模型在“模型配置”中选 “OpenAI-compatible”，地址填 `https://dashscope.aliyuncs.com/compatible-mode/v1`，
   即走本方案；“阿里百炼”供应商项保持现状（向量与连接测试）。

## 3. 不变的内容

DeepSeek 官方接口的行为与校验；DSH 子进程与制品；批准、外发策略、预算与审计；云模型外发规则；数据库守卫。

## 4. 实施与验证

- 测试：会话步骤校验（OpenAI 兼容：通过、模型不符拒绝、工具不符拒绝、`thinking` 被去掉；DeepSeek 原有用例不变）；
  发送路径（根地址与完整地址的目的地、本地 http 用 HTTP 连接、云地址必须 https）；`usage` 缺失为未知结果。
- 本机演练（`--http`，内网假模型，支持流式、usage 与工具调用）：登录用户在门户与智能体对话得到回复；
  知识问答智能体引用知识库内容；访客链接未登录对话两轮同一会话。之后做一次 DeepSeek 路径回归（只校验、不调用外部模型）。
- 更新 `docs/deploy/README.md`、`REFERENCE.md` 的模型要求，出 1.0.4 安装包。

## 5. 结果（2026-12-10，已实现）

- 提交：`92aad3c4`（`dsh_session.py` 按协议校验、`dsh_transport.py` 目的地与连接、`provider_boundary.py` 的 `chat_operation_endpoint`）及测试 `test_agent_session_openai_compatible.py`。DSH 子进程与制品未改；`dsh_offline.py` 的 DeepSeek 专用检查属于另一条路径（分析/连接探测），未动。
- 本机演练（`--http`，内网假模型，流式 + usage + 工具调用，请求中不含 `thinking`）：登录用户在门户得到回复（先调用知识检索工具，再回答“工作日 9:00–18:00”）；访客链接未登录两轮对话在同一会话内；DeepSeek 路径仅做单元测试回归，未调用外部模型。

