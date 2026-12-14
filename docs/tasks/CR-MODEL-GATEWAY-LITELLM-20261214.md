# CR-MODEL-GATEWAY-LITELLM：模型对接统一迁移到 LiteLLM（变更请求，已批准）

依据：用户 2026-12-14：添加阿里百炼 text-embedding-v4 时测试显示“结果未知”，要求核实对接逻辑，“如果问题还是比较大，是不是要考虑找一下有没有开源的模型对接的服务更合适”；
用户选择“直接迁移 LiteLLM”，2026-12-14 确认开始实施；模型详情中“被以下策略使用”区域“直接去掉”。本文只写相对路径，不含密钥。

## 1. 现状与问题（2026-12-14 核查）

- 直接原因：该模型以“对话模型”保存（类型默认对话且藏在高级设置），连接测试按对话接口调用；百炼明确返回
  404 `model_not_supported`，平台却记为“结果未知”（`provider_response_unproven`）。同一密钥按向量接口调用正常。
- 系统性问题：
  1. 对接路径分散：DeepSeek 官方经隔离子进程（连接测试、业务分析）或自研客户端（其他调用）；OpenAI 兼容走自研客户端另一套；
     百炼向量/视觉/重排走单独的百炼兼容探测；智能体对话经智能体会话宿主由平台转发；知识库经平台向量代理
     （`content/execution_broker.py` + `DirectEmbeddingTransport`），另有一处把 RAGFlow 固定配置为百炼的
     `text-embedding-v4` / `qwen3-rerank`（`content/ragflow_index.py`）。
  2. 返回解析是白名单式（`extra="forbid"`），厂商多返回一个字段即判为“结果未知”。
  3. 厂商明确拒绝（404/400）被归为“结果未知”，看不到原因。
  4. 推理参数要按厂商手工配置，模型类型需手工选择。

## 2. 可行性验证（2026-12-14，本机，用户提供的真实密钥，LiteLLM 1.112.2，发布于 2026-12-04）

| 调用 | 结果 |
|---|---|
| `deepseek/deepseek-flash`、`deepseek/deepseek-v4-pro`，流式，`reasoning_effort=high` | 成功，返回推理内容与推理词元数，用量完整 |
| `dashscope/qwen3.8-max`，流式，`reasoning_effort=high` | 成功，思考模式打开（推理词元 41） |
| `openai/qwen3.8-max`（百炼兼容地址）+ `enable_thinking` | 成功 |
| `dashscope/text-embedding-v4` 向量 | 成功，1024 维，用量完整 |
| `dashscope/qwen3.7-text-rerank` 重排 | 成功 |
| 对向量模型调用对话接口 | `NotFoundError` 404，原因原文可读 |
| 错误密钥 | `AuthenticationError` 401 |

## 3. 方案

1. 依赖：`litellm==1.112.2`（MIT；以 uv.lock 哈希锁定），作为平台进程内的 Python 库使用，不新增容器；
   通过补丁包随平台镜像交付。新增的间接依赖（openai、httpx、tiktoken、tokenizers、aiohttp、boto3 等）以发布满 7 天为限解析锁定（`--exclude-newer`）。关闭一切运行时联网：`LITELLM_LOCAL_MODEL_COST_MAP=True`、关闭遥测与回调、
   使用库内置的分词缓存。更新 TECH_STACK / DEPENDENCY_BASELINE：LiteLLM 由候选转为已采用（GATE-DEP-01 以本 CR 的验证与集成测试通过）。
2. 统一模型网关 `provider_execution/gateway.py`：对话（流式/非流式、工具调用）、向量、重排三类调用；所有模型调用只经此处。
   - 供应商映射：DeepSeek → `deepseek/<模型ID>`；阿里百炼 → `dashscope/<模型ID>` + 兼容模式地址；
     OpenAI 兼容与本地模型 → `openai/<模型ID>` + 地址。
   - 推理：业务分析助手发送 `reasoning_effort`（取该厂商支持的最高档），由 LiteLLM 换算为各厂商参数；
     “推理参数”选项只对 OpenAI 兼容与本地模型保留（LiteLLM 无法得知其后端写法时使用）。
   - 返回：使用 LiteLLM 的统一结果，只要求有内容与用量；多出的字段不再导致失败。各业务的输出校验
     （业务分析结构、意图识别等）与自动修正一轮保持不变。
   - 错误：按 LiteLLM 异常类型映射为明确的失败原因并显示厂商原文（截断、去除密钥）：密钥无效、模型不存在或不支持该接口类型、
     请求参数被拒、限流、超时、无法连接、厂商服务错误。只有请求已发出且未收到任何响应时才记为“结果未知”。
3. 改走网关的调用：连接测试（按模型类型分别用对话、向量、重排做最小调用）、业务分析助手（DeepSeek 也改用平台统一的
   业务分析请求，不再经隔离子进程）、意图识别、路由用例、指令修复、失败诊断、问数、数据分析、智能体对话
   （智能体会话宿主的模型请求由平台经网关发送，结果按 OpenAI 格式交回宿主）、知识库向量代理。
   `content/ragflow_index.py` 中写死百炼型号的配置改为使用管理员选定的向量模型，经平台向量代理调用。
4. 保留的治理：保存即批准、使用批准与用途、单次调度与幂等、用量计量与费用统计、审计、密钥加密保管（调用时解密后仅作为参数传入）、
   云端模型只允许 HTTPS、调用前按现有规则检查地址（云端须全部为公网地址，本地须在批准范围内）。
   变化：连接改由 LiteLLM 建立，不再固定到平台解析出的具体 IP（调用前检查与实际连接之间的 DNS 变化风险由用户接受）。
5. 移除：DeepSeek 隔离子进程模型校验路径（`dsh_transport`/`dsh_offline` 的模型调用部分与 Linux 自检的使用）、
   `deepseek_protocol` / `openai_compatible_protocol` 的自研解析、百炼兼容探测、`litellm_transport` 管道、
   模型调用专用的固定地址连接。CR-ANALYST-MAX-REASONING 的 A 部分随之不再需要。
6. 界面：模型类型移到主表单，并按模型 ID 自动识别（含 `embedding` → 文本向量，`rerank` → 重排，`vl` / `vision` → 视觉，其余对话），
   可手动改；模型详情去掉“被以下策略使用”区域及“完整引用统计尚未接入……”提示。
7. 已保存的模型无需重建；协议字段由网关按供应商与类型推导，已有批准在下次保存或测试时自动刷新。

## 4. 验证

- 单元与集成测试：网关映射、各错误类型、流式与用量、推理参数、各业务改走网关、知识库向量代理、界面类型识别。
- 服务器真实密钥验证（经用户同意后升级）：DeepSeek 与百炼的连接测试（对话、向量、重排）、业务分析助手、智能体对话、知识库启用与检索。
- 交付补丁包（基础 1.0.5）。
