# CR-ANALYST-MAX-REASONING：业务分析助手在 Linux 与各类模型上始终使用最高推理配置（变更请求，已批准）

依据：用户 2026-12-11：“业务分析助手还是需要使用最高推理配置，也就是打开模型的思考过程、推理强度设为最高”；
“不要直连兜底，就要推理最高保证我们的产出，如果接入其他的模型，也要配置拉到最高”。用户选择：不支持推理的模型
“允许但提示”；最高推理配置“只用于业务分析助手”。用户 2026-12-11 回复“批准”，并同意用真实密钥测试（DeepSeek、阿里百炼 Qwen）。本文只写相对路径。

## 1. 现状（2026-12-11 在用户服务器上核查）

- DeepSeek 官方接口（`deepseek-chat/1`）的连接测试与业务分析助手经隔离子进程（`services/dsh-gateway/model-validation/host-runner.mjs`
  + 锁定的 DeepSeek 组件）组装请求、解析推理流并校验输出；平台只负责注入密钥和 HTTPS 发送。
- 子进程启动自检 `os-proof.mjs verifySandbox()` 只认 macOS 隔离（`process.platform !== 'darwin'` 即失败），在 Linux 容器里输出
  `runner_failed`，请求未发出，页面显示“测试受阻”（`provider_response_unproven`）。子进程实际运行在 `dsh-sandbox` 容器内：
  `network_mode: none`、只读文件系统、`cap_drop: ALL`、`no-new-privileges`。
- 1.0.10（未部署）把 Linux 上的 DeepSeek 连接测试改为平台直连，业务分析助手在 Linux 上明确报错。
- 业务分析助手固定使用 `business-analyst-max/1`（打开思考过程、推理强度最高、600 秒超时），但只对 DeepSeek 官方接口生效；
  OpenAI 兼容模型走平台直连客户端，请求不带任何推理参数；阿里百炼对话模型被标为不可用于业务分析（`business_disabled`）。

## 2. 方案

### A. DeepSeek 官方接口：Linux 上同样经隔离子进程，不留直连
1. `os-proof.mjs`：Linux 上的自检改为不创建套接字的只读检查，全部满足才通过：`/sys/class/net` 只有 `lo`；`/proc/net/route`
   没有任何路由；`/proc/net/if_inet6` 只有回环地址。macOS 检查不变。DeepSeek 组件、`host-runner.mjs` 与版本锁定文件不变。
2. 撤销 1.0.10 的直连：`deepseek-chat/1` 的连接测试和业务分析助手在 macOS 和 Linux 上都经子进程；自检不通过时以
   `provider_sandbox_unavailable` 明确失败（页面显示原因），不改用直连、不降级。
3. 子进程在就绪前失败（`runner_failed`）时记录为 `provider_sandbox_unavailable`，不再显示为笼统的“受阻”。

### B. 其他模型：业务分析助手使用该模型的最高推理配置
1. 模型配置新增“推理参数”（对话模型，可选），取值之一，选择厂商预设时自动填为最高：
   | 取值 | 发送的参数 |
   |---|---|
   | `deepseek` | `thinking: {type: "enabled"}`（OpenAI 兼容方式接入的 DeepSeek） |
   | `qwen` | `enable_thinking: true`（思考预算不设上限，按模型最大） |
   | `openai_effort` | `reasoning_effort: "high"` |
   | `glm` | `thinking: {type: "enabled"}` |
   | `vllm_template` | `chat_template_kwargs: {enable_thinking: true}` |
   | `ollama_think` | `think: true` |
   | `none` | 不支持推理 |
2. 业务分析助手调用这些模型时：始终带上该推理参数；流式接收（`stream: true`、`stream_options.include_usage`）；超时 600 秒；
   打开推理时不发送 `response_format`，改由提示词要求 JSON，并由平台按现有业务分析输出规则校验；返回中的推理内容
   （`reasoning_content` / `reasoning`）不保存、不展示，只取最终答案。
3. 推理参数为 `none` 的模型可以用于业务分析助手，页面明确提示“该模型不支持推理，业务分析的产出质量可能下降”。
4. 连接测试按该模型的推理参数发送，通过即表示可以按最高推理配置使用。
5. 阿里百炼对话模型可用于业务分析助手：走 OpenAI 兼容方式（兼容模式根地址），推理参数默认 `qwen`。
6. 智能体对话、意图识别、路由用例、失败诊断、问数等其他调用保持现状，不加推理参数。

## 3. 不变的内容

地址规则、使用批准、数据外发、凭据加密、计量与审计；DeepSeek 组件与锁定制品；智能体对话与其他调用的模型参数。

## 4. 实施与验证

- 测试：Linux 自检（只有 lo 通过；有网卡或有路由不通过；不创建套接字）；DeepSeek 在 Linux 上经子进程、不直连；
  `runner_failed` 记为 `provider_sandbox_unavailable`；各推理取值的请求参数；流式解析时忽略推理内容、只校验最终答案；
  打开推理时不发送 `response_format`；`none` 模型的提示；阿里百炼对话模型可用于业务分析。
- 用户服务器验证（经用户同意后升级）：用假密钥分别走一次 DeepSeek 连接测试和业务分析助手，均应在 DeepSeek 返回 401
  （说明子进程在 Linux 上正常启动、组装请求并交由平台发出），不产生费用；最高推理的实际效果由用户用真实密钥在业务分析助手中确认。
- 其他厂商的真实接口只能按文档实现并用模拟服务测试；接入哪家，需用户用真实密钥测一次。
- 出补丁包 1.0.11（基于 1.0.5，取代未部署的 1.0.10）。

## 5. 结果（实现）

- A：`os-proof.mjs` 在 Linux 上改为只读检查 `/sys/class/net`、`/proc/net/route`、`/proc/net/if_inet6`（不创建套接字，不做 DNS），macOS 检查不变；Node 单元测试用可注入的读取函数覆盖（只有 lo 通过；多网卡、有路由、非回环 IPv6、读取失败都不通过）。该文件不在 `artifacts.lock.json` 中（锁定的是 `host-runner.mjs`，未改动）。
- A：撤销 1.0.10 的直连。`dsh_model_sandbox_available()` = macOS，或 Linux 且设置了容器启动器（`PLATFORM_SANDBOX_EXEC`）；否则 `provider_sandbox_unavailable`，不降级。子进程在 `ready` 之前返回 `failure` 帧同样记为 `provider_sandbox_unavailable`。
- B：模型配置新增可选 `reasoning`（对话模型）；经使用批准读取器进入准入配置 `openai_compatible.reasoning`（迁移 0157 允许该键），修改即新修订，按“保存即批准”重新批准。仅业务分析助手与连接测试发送推理参数（开启推理时流式、不发 `response_format`、忽略推理增量、要求用量块、校验最终 JSON）。
- B：阿里百炼对话模型改走 `openai-compatible/1`（兼容模式根地址）；向量、重排、视觉保持 `dashscope-compatible/1`。已有的百炼对话批准因协议变化显示“需要重新批准”，下次保存或测试连接时自动重新批准。
- B：资格读取新增 `analyst_reasoning`；页面仅在推理确实开启时显示“最高推理配置”，`none` 显示“该模型不支持推理，业务分析的产出质量可能下降”。
- 服务器验证助手：`python -m tools.deploy.verify_model_reasoning`（密钥只从标准输入读取，只输出状态、失败码、HTTP 状态、词元数、是否校验通过、耗时）。
- 补丁包 1.0.11（基于 1.0.5，取代未部署的 1.0.10）。

## 6. 补充（2026-12-11，用户决定）

服务器验证（1.0.11，真实密钥，无密钥或内容写入文档）：
- DeepSeek 官方接口经隔离子进程、最高推理：HTTP 200，约 55 秒，推理 7902 / 输出 10102 词元；结果为 `content_rejected`（`schema`，问题路径指向 `human_tasks[1].assignment`）。子进程把格式不符作为正常的内容拒绝结果返回。
- 阿里百炼 `qwen-plus`（兼容模式，推理 `qwen`）经 OpenAI 兼容路径：HTTP 200，约 100 秒，返回合法 JSON，但个别操作缺字段、多出 `value`、规则 `conditions` 过短，原先整个调用被记为 `provider_output_schema_invalid`。

处理：
1. **格式不符与 DeepSeek 一致**：OpenAI 兼容路径的业务分析助手调用，在 JSON 可解析但不符合分析助手格式时，返回正常的 `content_rejected`（`code: schema`，最多 20 条 `problems`，只含路径、类型与平台规则文字，不含模型原文）；不是 JSON 时为 `invalid_json`；该调用已完成，用量照常计量。校验与子进程相同（`parse_provider_analyst_output`，含规范化）。连接测试仍要求合法回答；其他调用（意图、路由、诊断、问数、分析等）不变。
2. **自动修正一次**：业务分析助手本来就有一轮自动修正（`ConfiguredModelRuntime._analyst_repair`）：回合因 `analyst_output_schema` / `analyst_output_invalid_json`（以及平台领域规则拒绝）失败时，平台以固定幂等键 `analyst-repair:<回合>` 追加一个修正回合（消息「按以上问题修正后重新生成」，上一回合的问题路径与规则文字已作为反馈写入对话），单独准入、单独流水与计量；截断与修正回合本身失败都不再重试；同一回合重试不会产生第二个修正回合，因此最多两次调用。修正回合使用同样的最高推理配置，页面显示“平台校验未通过，正在自动修正…”。该机制与传输方式无关，OpenAI 兼容路径在 1 之后才拿到问题明细，修正才真正生效。无需改动锁定的 DeepSeek 组件（修正信息走对话消息，不新增上下文字段）。
3. 修正会多一次计费调用。
