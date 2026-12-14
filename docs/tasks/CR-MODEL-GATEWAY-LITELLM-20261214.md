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

## 5. 阶段一实施记录（2026-12-14）

范围：依赖、网关、连接测试、业务分析助手、内部业务调用、界面。智能体对话、知识库向量代理与 `ragflow_index.py`、旧代码删除、补丁包属于阶段二。

**依赖**：`litellm==1.112.2`（MIT，wheel `sha256:8e5ec5f4e5904551bcd1406b8f1ca81c5693b8a3e19411389708aa2535469e57`）。解析后新增或变化的包共 40 个，
上传日期均不晚于 2026-12-07（截止日）。解析时有 7 个包的最新版本发布不满 7 天，已用 `apps/api/pyproject.toml` 的
`exclude-newer-package` 固定到截止日之前的版本（boto3、botocore、filelock、hf-xet、huggingface-hub、openai、regex）。
已有依赖只有一处变化：`importlib-metadata` 10.2.0 → 8.9.0（LiteLLM 的版本约束，同时移除了只被 10.x 使用的 `lazy-importer`）。

| 包 | 版本 | 原版本 | 上传日期 | 许可证 |
|---|---|---|---|---|
| sniffio | 1.3.1 | - | 2024-02-25 | MIT OR Apache-2.0 |
| hyperframe | 6.1.0 | - | 2025-01-22 | The MIT License (MIT) |
| httpcore | 1.0.9 | - | 2025-04-24 | BSD-3-Clause |
| aiosignal | 1.4.0 | - | 2025-07-03 | Apache 2.0 |
| frozenlist | 1.8.0 | - | 2025-10-06 | Apache-2.0 |
| fastuuid | 0.14.0 | - | 2025-10-19 | BSD License |
| jmespath | 1.1.0 | - | 2026-01-22 | MIT |
| importlib-metadata | 8.9.0 | 10.2.0 | 2026-03-20 | Apache-2.0 |
| requests | 2.34.2 | - | 2026-05-14 | Apache-2.0 |
| hpack | 4.2.0 | - | 2026-06-23 | MIT |
| aiohappyeyeballs | 2.7.1 | - | 2026-07-01 | PSF-2.0 |
| h2 | 4.4.1 | - | 2026-08-03 | MIT |
| httpx2-jsfetch | 1.0 | - | 2026-08-07 | ? |
| tiktoken | 0.14.0 | - | 2026-08-17 | MIT License |
| tqdm | 4.70.1 | - | 2026-09-11 | MPL-2.0 AND MIT |
| urllib3 | 2.8.0 | - | 2026-09-15 | MIT |
| yarl | 1.25.1 | - | 2026-09-15 | Apache-2.0 |
| propcache | 0.5.4 | - | 2026-09-16 | Apache-2.0 |
| fsspec | 2026.9.0 | - | 2026-09-18 | BSD-3-Clause |
| python-dotenv | 1.2.4 | - | 2026-10-01 | BSD-3-Clause |
| tokenizers | 0.23.3 | - | 2026-10-09 | Apache Software License |
| aiohttp | 3.14.5 | - | 2026-10-11 | Apache-2.0 AND MIT |
| truststore | 0.10.5 | - | 2026-10-12 | MIT |
| s3transfer | 0.19.3 | - | 2026-10-19 | Apache License 2.0 |
| multidict | 7.2.1 | - | 2026-10-24 | Apache-2.0 |
| hf-xet | 1.8.0 | - | 2026-10-30 | Apache-2.0 |
| jiter | 0.19.0 | - | 2026-11-06 | MIT |
| certifi | 2026.11.20 | - | 2026-11-20 | MPL-2.0 |
| charset-normalizer | 3.5.3 | - | 2026-11-23 | MIT |
| httpx | 0.29.0 | - | 2026-11-26 | BSD-3-Clause |
| pydantic-settings | 2.16.4 | - | 2026-12-03 | MIT |
| boto3 | 1.44.19 | - | 2026-12-04 | Apache-2.0 |
| botocore | 1.44.19 | - | 2026-12-04 | Apache-2.0 |
| filelock | 4.3.3 | - | 2026-12-04 | MIT |
| huggingface-hub | 2.6.0 | - | 2026-12-04 | Apache-2.0 |
| litellm | 1.112.2 | - | 2026-12-04 | MIT |
| openai | 3.65.0 | - | 2026-12-05 | Apache-2.0 |
| regex | 2026.12.6 | - | 2026-12-06 | Apache-2.0 AND CNRI-Python |
| httpcore2 | 2.18.1 | - | 2026-12-07 | BSD-3-Clause |
| httpx2 | 2.18.1 | - | 2026-12-07 | BSD-3-Clause |

**离线**：模块级与容器环境都设置 `LITELLM_LOCAL_MODEL_COST_MAP=True`（`provider_execution/__init__.py`、`platform.Dockerfile`、`compose.yaml`）；
关闭遥测、回调，`drop_params=False`，每次调用 `num_retries=0`、`max_retries=0`。LiteLLM 在第一次模型调用时才加载（导入约 3 秒，不拖慢进程启动）。
本机构建平台镜像后在 `docker run --network none` 中验证：导入 LiteLLM、经网关的 mock 对话、流式、错误映射均成功，
并且对 `socket.connect` / `getaddrinfo` 的监视记录为空（没有任何联网尝试）。镜像大小 858 MB（1.0.4）→ 1.29 GB（+约 430 MB，主要是 LiteLLM 及 boto3、tokenizers、huggingface 等依赖）。

**网关与错误映射**：`provider_execution/gateway.py`（`ModelGateway.chat/embed/rerank`、`GatewayTarget`、`GatewayError`）。DeepSeek → `deepseek/<ID>`，阿里百炼 → `dashscope/<ID>`，
其余 → `openai/<ID>`；最高推理：DeepSeek、阿里百炼用 `reasoning_effort="high"`，其他后端按“推理参数”选项（`extra_body` 或 `reasoning_effort`）。
调用前沿用现有地址规则检查（云端须 HTTPS 且解析结果全为公网；本地须在批准的地址范围内），不再固定到具体 IP。错误映射：
密钥无效 / 无权限 → `provider_invalid_key`；404 → `provider_model_unsupported`；400 / 422 / 超长 / 内容策略 → `provider_request_rejected`；
429 → `provider_rate_limited`；超时 → `provider_timeout`（结果未知）；连接 / DNS / TLS 失败 → `provider_connect_failed`（有底层套接字错误视为未发出，否则结果未知）；
5xx → `provider_service_error`（结果未知）；其余 → `provider_response_unproven`。厂商原文去除密钥、截断 300 字后写入完成记录的 `failure_detail`
（完成记录的 payload 没有键白名单，无需迁移），并随连接测试结果显示在中文原因之后。新增：`provider_usage_missing`（流式结束没有用量）、
`provider_dimension_mismatch`（向量维度与声明不符）。

**改走网关的调用**（`GatewayTransport`，`provider_execution/gateway_transport.py`）：

| 调用点 | 网关方法 |
|---|---|
| 连接测试（`manual_probe` / `configured_model` 的 `connection_test` 声明）对话 / 视觉 | `chat("ping", max_tokens=1)` |
| 连接测试 向量 / 重排 | `embed(["ping"])`（对照声明维度）/ `rerank("ping", [...])` |
| 业务分析助手 `run_analyst`（所有供应商，含 DeepSeek 官方） | `chat(max_reasoning=True, stream=True)`，随后 `parse_provider_analyst_output`；自动修正一轮不变 |
| `agent_intent.py`、`routing_cases.py`、`instruction_repair.py`、`failure_diagnosis.py`、`analytics_model.py`（及问数、数据分析） | `chat(json_object=True)`，原有提示与校验器不变 |

`local_credential_server` 不再选择 `DshExecutionTransport`；`runtime.py` 的真实传输检查改为 `GatewayTransport`。

**仍在旧路径（阶段二处理）**：智能体对话（`dsh_session.py` / 会话宿主）、知识库向量代理（`content/execution_broker.py`、`DirectEmbeddingTransport`）与 `content/ragflow_index.py`；
`AdmittedHTTPStransport`、`DshExecutionTransport`、`deepseek_protocol`、`openai_compatible_protocol`、`litellm_transport` 等旧模块仍在仓库但已不被已迁移的路径使用。
视觉模型的批准协议（`approval_protocol`）原本就不支持，本阶段未改。

**界面**：模型类型移到主表单（模型 ID 之后），新建时按模型 ID 自动识别（`rerank` → 重排，`embed` → 向量，`vl` / `vision` / `ocr` → 视觉，其余 → 对话），手动改过后不再自动变，
已有模型不自动变；推理参数只对 OpenAI 兼容、本地模型和自定义供应商的对话模型显示；阿里百炼预设不再填 `qwen`；去掉模型详情中的“被以下策略使用”及“完整引用统计尚未接入”；连接测试失败时在中文原因后显示厂商返回的原文。

## 6. 阶段二实施记录（2026-12-14）

**A. 智能体对话**：智能体会话宿主（`agent-host`）每一步发出 OpenAI 格式的流式请求并解析 SSE 响应（`chunk.choices[].delta.content` / `delta.tool_calls`（含 `index`、`id`、`function.name/arguments`）/ `finish_reason` / 带 `usage` 的末尾块 / `[DONE]`，见
`infra/deploy/artifacts/agent-session/agent-host.mjs` 的 chat-completions 适配器）。平台侧 `dsh_session.DshSessionStepTransport` 现在：沿用 `step_validator` 的封闭请求校验（模型、工具、消息形状、步骤大小）→
`ModelGateway.chat(messages, tools, max_tokens, stream=True, temperature(测试对话为 0), thinking_off=True)`（不带推理参数；DeepSeek 显式关闭思考，与原先一致）→ 用结果合成同样形状的 SSE 体
（`step_sse`：一个内容/工具调用增量块、一个 finish 块、一个 usage 块、`[DONE]`）交回，`ProviderStepExecutor` 与调用记录、计量、步骤超时、取消、会话沙箱容器都不变。预览流：网关把内容增量交给回调，转成 SSE 增量块喂给原有的 `StepStream`。

**B. 知识库**：`content_provider/transport.py` 的 `DirectEmbeddingTransport`（固定地址的直连）换成 `GatewayEmbeddingTransport`，被 `NormalKnowledgeBroker`（`abp knowledge enable` 路径，`content/execution_runtime.py`）和实时 RC2 代理（`content/live_composition.py`）共用；
经纪人原有的请求校验、预算、计费、响应校验不变，传输只发一次 `ModelGateway.embed(inputs, dimensions=…)` 并返回 `/embeddings` 形状的 JSON（`data[i].embedding/index`、`model`、`usage`）；经纪人不提供重排。
`content/ragflow_index.py` 的 `_configure` → `configure_tongyi`（写死 `text-embedding-v4`、`qwen3-rerank`）：它只在 `main.py` 找到本机 `.local/ragflow-v1.0.0-rc2/docker/.local-api-token` 时才被挂载（向上查找当前目录的 `.local`，只有开发机有），
容器镜像里没有 `.local`，所以在容器产品里没有任何东西选择它（`get_index` 返回 503）；容器的知识库走经纪人路径。因此未改动该文件，仅在此记录。

**C. 阶段一遗留**：
- 视觉模型：`approval_protocol` 现在把视觉模型当作对话（文字进文字出）：通用 OpenAI 兼容与阿里百炼的视觉都走 `openai-compatible/1`，批准里携带对话选项（迁移 0158 只放宽“登记类型 = 批准类型”一条守卫：视觉登记可带对话批准），连接测试用对话 ping；界面同步。此前阿里百炼视觉在批准读取时被拒绝。
- 数据分析与问数：两者都是 `RealAnalyticsModelProvider` 的子类，默认传输即 `GatewayTransport`，各自的校验器（`DatasetAnalysisOutput`、`DataQaModelOutput`）由 `validate_workload` 按执行规格选择；已加测试逐个核对。
- 资格 / 就绪代码：连接测试的完成记录只被读取状态、证据类型与用量，不读取输出内容；探测不再要求回答符合业务分析格式，因此无需改动。
- **阶段一遗漏的容器启动问题（已修）**：`tools/local_runtime/serve.py` 的 `dsh_probe_expected` 在配置了启动工件时断言传输为 DSH，改用网关传输后容器会在启动时断言失败；现改为 `gateway_probe_expected`
  （容器组合下断言并安装批准范围与阶段观察器）。

**D. 删除的旧代码（均已确认没有产品代码选择它们）**：`provider_execution/dsh_transport.py`、`dsh_offline.py`（DeepSeek 隔离子进程模型路径及 `dsh_model_sandbox_available`）、`litellm_transport.py`（外部管道；两个适配器标识常量移到 `governed_agent.py`）、
`services/dsh-gateway/model-validation/platform-integration.py`（只运行已删测试的脚本）；`local_credential_server` 不再有 `dsh_artifact` 参数，`serve_container` / `local_acceptance` 不再读取该工件（`--dsh-artifact-manifest` 参数仍被接受并忽略，以免已有启动配置失效）。
同时删除只测试这些代码的测试：`test_dsh_offline_cleanup`、`test_dsh_host_boundary`（其中仍属于分析助手提示结构的用例迁到 `test_analyst_prompt_schema.py`）、`test_dsh_host_integration`、`test_dsh_model_integration`、`test_deepseek_dsh_route`、`test_analyst_output_truncation`、
`test_dsh_prompt_schema_integration`、`test_analyst_core_postgres`（依赖已删的 DSH 宿主夹具）、`test_litellm_transport`；`test_dsh_composition` 改写并更名为 `test_gateway_composition`；`test_content_provider_transport` 与地址策略中固定地址传输的用例改为网关版本。
**保留（仍被引用，需要单独一轮清理）**：`AdmittedHTTPStransport`、`ProviderHttpClient`、`deepseek_protocol`、`openai_compatible_protocol`、`destination.py` 里的固定连接类。它们不再被任何已迁移的产品路径选择，但被约 15 个测试文件和公共夹具
（`test_deepseek_protocol.configured`、`test_openai_compatible.admission` 等）引用，`policy_limits.py` 仍引用 `deepseek_protocol` 的常量；移除需要先把夹具迁到独立模块。`ProviderUsageResult` 仍在 `provider_http.py`。
**建议另行决定**：镜像中的 `artifacts/model-host/model-host.mjs` 以及 `artifacts.lock.json` 的 `model-host`、`host-runner`、`model-validation-profile`、`canonical-hash` 条目、`prepare_container.py` 写出的 `dsh-artifact-manifest.json`（现在只作为“容器组合”标记）和 `tools/analyst_core_supervisor.py` 已不被运行时使用，可一并移除；
`os-proof.mjs` 由其他回归脚本共用，建议保留。

**E. 验证助手**：`tools/deploy/verify_model_reasoning.py` 改为 `--case probe|analyst|agent-step --provider deepseek|bailian|openai --model … [--type chat|vision|embedding|rerank] [--endpoint …] [--reasoning …] [--repair]`，密钥只从标准输入读取，只输出有限事实（状态、失败码、厂商原文摘要、词元数、推理词元数、结果类别与问题路径、校验是否通过、耗时）。
