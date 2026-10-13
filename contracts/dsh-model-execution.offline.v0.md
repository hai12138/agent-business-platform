# DSH 模型离线执行契约 v0

Authority: [CR S6 DSH MODEL 001](../docs/tasks/CR-S6-DSH-MODEL-001-offline.md)。
状态：供已批准的离线实验实施；**不是生产 API、发布产物或账本迁移契约**。
唯一 writer：Codex。Cursor 实现此契约，有差额先回报，不能自行改合同获得通过。

## 目标和职责

连接验证与 Analyst 生成共用一个冻结 DSH 模型调用模块、相同快照解析与凭据解析规则。
二者只在输入构造和业务内容验证上不同。平台仍拥有权限、预算、幂等账本、模型默认策略、
凭据生命周期、Proposal 确认及 Draft 持久化；DSH 负责模型协议和响应转换。

第一阶段仅使用 deepseek-official 的 Chat Completions 原生适配器。pi-ai 是后续扩展参考，
不在本次构建范围。不得启用完整 Agent loop、工具、自动重试、自动模型回退、压缩、标题生成、
文件上传、会话上报、插件清单上报或真实 DSH 用户目录。DSH Core 不变。

原有 platform-dsh-gateway/1、ToolRuntime profile、Gateway 1.0/1.1 及其 hash 原样保留。
本实验不增加 HTTP 路由或监听服务。平台自有进程内实验端口 run(request, dependencies)
返回 Promise<receipt>；这不是预先批准的跨进程生产传输协议。

## 来源与真实复用要求

- 上游仓库 https://github.com/deepseek-ai/deepseek-harness
- tag dsh-v0.1.6-alpha.2；commit ddefc45fbc7f8e46dd73185e68295696d1297887。
- 公有入口：@deepseek-ai/cordis、@deepseek-ai/dsh-llm、@deepseek-ai/dsh-llm-deepseek。
- 使用真实 LlmRuntime、DeepSeekAdapter、ctx.llm.prepareCall(config, signal)，
  再消费一次 prepared.stream(options)。不得 mock 整个 DSH 或重写 SSE parser 作为复用证据。
- 官方入口导出的 resolveAdapterOptions、DeepSeekFileStore、DeepSeekUploadIndex 可用于
  显式隔离配置和临时索引；上游私有 session/database 类型不得跨出模块。
- 构建器只按锁定源码的公有包入口解析到源码；不修改上游 package.json、锁或源码，
  不把第三方源文件复制进平台提交。记录真实源码和全部实际打包依赖的版本、hash、license。

## 输入

下表是封闭实验 DTO；所有 ID 均为虚构 UUID，额外字段拒绝。它们不指向真实账户或模型。

| 字段 | 约束 |
| --- | --- |
| contract | 固定 platform-dsh-model-offline/0 |
| execution_id | UUID，实验调用关联键；同键不得再次发送 |
| source_id | UUID，平台工作项的模拟身份；Analyst 场景代表 job ID，不是 DSH session ID |
| purpose | connection_probe 或 analyst_generation |
| snapshot | 下表定义的不可变非秘密配置 |
| input | connection_probe 固定为 {kind: connection_probe}；Analyst 为 {kind: analyst_context, context: JSON object}，仅虚构数据、UTF-8 JSON 最多 16384 bytes |

snapshot 的字段全部必填：

| 字段 | 约束 |
| --- | --- |
| owner_id / registry_id / credential_generation / policy_id | UUID；用于隔离、关联和模拟授权检查，不授予真实权限 |
| registry_revision / policy_revision | 严格正整数 |
| provider | deepseek-official |
| model | 非空字符串，最多 200 字符；来自本次快照，不自动换模型 |
| base_url | 本实验仅 https://api.deepseek.com；只供 stub 校验，绝不允许真正访问 |
| protocol | chat-completions；不得依赖上游 messages 默认值 |
| timeout_ms | 严格整数 1..120000；正向基准 30000，故障测试可缩短 |
| max_output_tokens | 严格整数 1..393216；正向基准 1024 |
| retry_limit | 固定 0 |
| reasoning_effort | 固定 off；同时锁定上游 thinking:disabled |
| wire_stream | 固定 true，仅描述本离线 DSH 适配器事实 |

请求进入时校验并深拷贝冻结。snapshot_hash 对此非秘密对象使用平台现有
business.version.snapshot_hash 的 canonical JSON 规则；以 Python 结果作互操作基准，
不能用任意 JavaScript 属性顺序哈希。凭据值、请求正文不得进入快照或日志。

同一执行必须保持 registry/revision/generation/owner/provider/model/endpoint/policy 关联。
两种测试分开：只修改适配器的可变配置容器为 B、模拟授权仍允许 A 时，已准备的 A 不混入 B；
若权威 revision/generation 已撤销 A，则 isCurrent(A)=false，A 必须零发送。
不同 owner/generation 不能复用旧回执。requestDigest 覆盖完整 request，使用同一
Python canonical JSON 规则；不只计算 snapshot。正向 fixture model 为 deepseek-flash，
只是锁定适配器的输入，不声明供应商可用性。

## 依赖注入与网络隔离

dependencies 不是可序列化 DTO，且只由测试宿主提供：

- resolveCredential(snapshot)：返回固定虚构凭据或明确缺失；只能按相同快照解析。
  不读取真实环境变量、.env、DSH_HOME、Key 文件、数据库或浏览器。
- isCurrent(snapshot)：模拟当前授权和精确配置检查；发送前及结果返回前分别检查。
  返回 false 不会调用供应商；发送后失效时不得把输出交给业务消费，不重发。
- consumeOnce(execution_id, requestDigest)：由宿主拥有的原子测试替身，返回
  new（含唯一 claimHandle）、pending（含 fixture 记录的累计 dispatch_count）、
  terminal（含已存 receipt）、conflict 四种封闭结果。
  必须在进入模拟发送前得到 new；并发同键只有一个 winner，其他结果均不得发送。
  requestDigest 覆盖 owner/generation 和完整输入；不同请求返回 conflict。
- finishOnce(claimHandle, receipt)：仅 new 的 winner 可提交一个终态；同值重复提交只读回，
  不同终态拒绝覆盖。保存失败保留占位，既不解锁也不补发；只返回有限 receipt 错误。
  这两个依赖及其故障都只用内存 fixture，不新造生产恢复协议。
- signal：外部取消。总时限从端口进入开始覆盖准备、凭据解析、发送、读取和验证；
  streamIdleTimeoutMs 不能替代总时限。超时后隔离/销毁本次上下文，并围栏迟到回调。
- fetch：只消费内存中的固定 HTTP/SSE fixture，先安装再加载 DSH；不保留或回退到真实 fetch。

在清空继承环境的实验子进程内运行；只显式提供运行工具需要的非敏感配置，临时工作/索引
路径通过任务专用变量或参数传入，不覆盖 HOME/CODEX_HOME。导入前阻断所有实际网络/DNS
通道；拒绝代理、重定向、文件接口和非预期 URL。记录“模拟 fetch 调用数”和
“实际网络尝试/连接数”，两者不能混称；整个实验实际出网必须为 0。
要对隔离装置本身做负向测试，证明意外网络调用在连接前被阻断。

调用公有 DeepSeekAdapter 时显式注入虚构 resolveApiKey、固定虚构 resolveUserId、
空 request extensions，以及指向临时索引的 resolveFiles。禁止默认插件回退读取真实
环境/用户目录；不装载 session log、inventory 或 image 插件，不执行任何真实 credentials resolver。
即使 text-only 不会用到文件索引，也必须排除构造器触达真实 DSH_HOME 的路径。

## 一次调用和两类内容

显式配置 retryPolicy 的 maxRetries:0；不装载重试执行插件或 Agent loop。
真正验收标准是每个执行的模拟 fetch 次数为 0 或 1，不能只检查配置。
prepareCall 返回 one-shot handle；二次使用与配置不匹配必须拒绝。
固定最多收集 262144 bytes 的模拟供应商响应和 65536 bytes 的完整文本输出；
超过限制取消并返回 invalid_content，不继续缓冲、不重发。该实验上限不是生产配置变更。

connection_probe：使用固定极短文本“Reply with OK.”，不带 AnalystResponse schema、
业务上下文、工具或自动追问。接收完整非空纯文本响应才有 probe_ok；不要求逐字等于 OK。
空白、未正常结束、截断、工具调用均不算 probe_ok。这只证明离线基础生成行为。

analyst_generation：输入为虚构上下文，输出经平台已有 AnalystResponse 类型验证。
验证在 DSH 模块的消费侧发生，不修改 DSH Core 或复制一份宽松 schema。
DSH 输出完成、JSON 有效、AnalystResponse 有效是不同事实；失败不得自动修复提示或再调用。
有效结果按当前 Python model_dump(mode=json) 与 canonical JSON/hash 规则输出。
不写 Proposal/Draft，不自动确认，不执行任何业务工具。

## 输出与错误

receipt 是封闭的实验 DTO：

| 字段 | 约束 |
| --- | --- |
| contract / execution_id / source_id / purpose / snapshot_hash | 精确关联输入；hash 为 64 位小写十六进制 |
| evidence_kind | 固定 synthetic_transport；不能设置 real_provider |
| dispatch_count | 0 或 1，表示本执行进入模拟 fetch 的次数，不证明真实供应商已收到 |
| transport_state | not_sent、rejected、complete、unknown |
| finish_reason | null、stop、tool_calls、max_tokens、error、cancelled；来自已观察到的 DSH 终态，不推测 |
| content_state | not_checked、probe_ok、analyst_valid、invalid |
| usage_state | unavailable、reported、invalid |
| usage | null 或 {input_uncached_tokens, output_tokens, total_tokens, cache_read_tokens, cache_write_tokens, reasoning_tokens}；各值为非负整数或 null，不推算缺失字段 |
| error | null 或 {stage, code, http_status}；stage/code 为下列白名单，http_status 为 null 或 100..599 整数 |
| output | null、probe 的完整文本，或已验证的 AnalystResponse JSON；只在测试进程消费，不写日志 |
| output_hash | null 或 snapshot_hash({output: output})；与现 ProviderAnalystWorker 的包裹形式相同；无有效完整输出时为 null |

stage 白名单：configuration、credential、authorization、dispatch、http、stream、
content、usage、receipt。code 白名单：invalid_config、credential_missing、credential_invalid、
state_changed、duplicate_in_flight、idempotency_conflict、auth_rejected、quota_exceeded、
rate_limited、invalid_request、provider_server_error、transport_error、timeout、cancelled、
incomplete_response、invalid_content、usage_unavailable、usage_invalid、internal_error。
error、日志和交付证据不能包含异常 message、stack、cause、请求 header、凭据、
模型原始正文或供应商原始错误体。receipt.output 仅允许上表定义的虚构测试结果，
在隔离进程内消费；不将其输出到诊断日志。

HTTP 401/403 -> auth_rejected，并保留具体 status；429 按上游有证据的 QUOTA/RATE_LIMIT
分别映射，不能猜；400/413 -> invalid_request；5xx -> provider_server_error。
TIMEOUT、ABORTED、STREAM_CLOSED/EMPTY_RESPONSE 和 TRANSPORT 映射相应安全类别。
未知或未经验证的上游错误不虚构原因；记录有限类别并报告映射缺口。

transport_state 只描述观测：
not_sent 表示确定没进入模拟 fetch；rejected 表示收到明确 HTTP 非成功响应；
complete 表示正常完整结束；unknown 表示发送可能开始但结果未确认。
任何 HTTP 状态、取消或 DSH 完成事件都不能证明“不计费”。
流完成后业务校验失败可保留 transport_state=complete、content_state=invalid；
有效的 usage 独立保留，不能因为内容失败抹掉，也不据此伪造供应商账单。
usage 缺失或非法必须可见，不填 0；内容成功不能掩盖 usage 问题。
error 优先保留导致中止的传输/内容原因；只有内容正常时才以 usage 问题为主错误。
usage_state 独立表达被主错误遮蔽的缺失/非法情况；非法数值不得塞进整数 DTO。
DSH inputTokens 表示未缓存输入，不是现有平台 prompt 总数；缓存命中/写入单列。
reasoningTokens 不再叠加到 output_tokens。费用映射本轮不实现；未来必须核对三种输入
及 output 的计数关系和定价，不能重复减缓存或补造总数。

pending 或预占位恢复返回 unknown/not_checked、output=null、usage_state=unavailable，
error 为 dispatch/duplicate_in_flight；它不创造一个新的持久终态。
terminal 重读先验证当前 owner/config/authority，只读同一 receipt。dispatch_count 始终表示
原执行的累计模拟发送次数，不是本次读取次数；证据另列本次新增发送 0。
conflict 返回 not_sent/not_checked、dispatch_count=0 和 idempotency_conflict，不能泄露旧结果。

同键重读不再次调用；执行中断后以预先占位的 fixture 模拟重新进入，按上文 pending 映射返回，
且 dispatch_count 不增加。这只证明消费已占位状态的逻辑，不证明 PostgreSQL 原子性或
真实服务重启恢复。迟到响应不能覆盖终态，也不能附着到另一模型/owner。
结果 sink 抛错时不得再次调用；结果保存失败与供应商是否完成分开报告。

## 必须提交的离线证据

| 编号 | 用例与关键断言 |
| --- | --- |
| D01 | 真正加载冻结 DSH 公有适配器，固定 text-only request；模拟 fetch=1，actual network=0 |
| D02 | connection_probe 正常完整文本、空白、截断、工具调用；不包含 Analyst schema |
| D03 | Analyst 合法/非法 JSON、合法 JSON 但 schema 不符；复用原 typed validator；不产生业务事实 |
| D04 | A/B 快照切换、owner/generation 交叉、准备后配置突变；关联准确，错误目标零发送 |
| D05 | 凭据缺失/非法、发送前取消、准备/凭据解析超时；零发送，迟到 resolver 不能发送 |
| D06 | 401、403、400、413、429 限流/额度、500、503；具体 status 保留，均无重试 |
| D07 | 首响应超时、流空闲、持续分片超过总时限、中途断流、畸形 SSE；至多一次发送 |
| D08 | usage 正常/缺失/非法与有效/无效内容组合；不补 0、不抹证据、不释放费用 |
| D09 | 重复/并发执行、one-shot handle 二次用、同键不同请求；至多一次发送 |
| D10 | 消费预占位 fixture、迟到响应、结果 sink 失败；零新增发送、不假称真实重启恢复 |
| D11 | 意外网络/DNS/代理/重定向/文件操作被阻断，输出与日志无虚构 secret canary |
| D12 | Python/Node canonical hash 一致；输出来源、依赖闭包、工具架构与兼容差额完整 |

每行附期望与实际、发送次数、退出码和最小无敏感证据，不能只交 PASS 或测试总数。
不同失败共用 fixture 时仍分别断言。可以借用上游测试模式，不能直接运行启用了环境凭据的 E2E。

## 实验与生产之间的停止点

本实验不写生产 Admission、Claim、Completion、ConnectionTest、qualification 或任何账本。
不得将 probe_ok 改名为现有 passed，更不能解除历史 unknown 或增加测试名额。
现有 0062/0063/0064/0071/0072 及最终安装的 trigger 保持不变。

下一阶段须明确审查：供应商 stream:true 与现 stream:false 的差异、Probe 独立资格门槛、
usage/费用与结构失败的持久化映射、幂等读取恢复、精确 owner/config/egress 检查、
跨进程凭据交付、真实 TLS/DNS/总时限/取消、可复现 Gateway 构建及 ARM/AMD 各自证据。
一次 Mac 离线通过不代表 AMD/ARM 交付，也不代表真实 Proposal/Draft 闭环通过。
