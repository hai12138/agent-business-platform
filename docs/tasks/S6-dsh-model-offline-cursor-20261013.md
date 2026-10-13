# Cursor DSH 模型离线验证任务

任务 ID：S6-DSH-MODEL-OFFLINE-01。状态：**READY TO FORWARD**；没有假定 Cursor 已启动。
用户已批准优先复用锁定 DSH、不引入 LiteLLM，先离线验证；此任务到回报即结束。
Codex 负责契约、前端和审查；Cursor 是下述隔离实现唯一 writer。

## 给 Cursor 的完整指令

请接手本任务并执行到离线证据回报。先读 AGENTS.md、baseline README/Architecture/Tech Stack/
Dependency/Execution/V1 DoD、CONTEXT.md、PROJECT_STATUS.md（其“未开始”是历史状态）及：

- [批准的离线 CR](CR-S6-DSH-MODEL-001-offline.md)
- [必须遵循的离线合同](../../contracts/dsh-model-execution.offline.v0.md)
- [当前连接修复记录](S6-connection-ui-review-20261013.md)
- contracts/model-configuration.v2.md、model-credentials.v1.md、
  model-credentials-persistent.v1.md、model-key-reveal.v1.md、business-analyst.v1.md、
  dsh-gateway.v1.md、ADR 0002、services/dsh-gateway/artifact.lock.json。

工作目录：当前 deepseek-test-activation 开发隔离树的 source 根，禁止在主仓库或运行 release 写代码。
分支：codex/deepseek-connection-20261012。代码基准：
24a71806db7896c7ae421f2338df3c850b87108d；上方新增的三份 Codex 文档提交是任务包。
精确任务包提交 SHA 随转发消息提供。开始时记录实际 HEAD，确认它等于该 SHA，
并确认 24a7180..HEAD 只有这三份文档；不因 checkout 较新就混入其他工作。
运行对照 469a34c60304c1d2ef84870e7ec91229b1f154ee 只读，禁止修改或重启。
DSH 固定 dsh-v0.1.6-alpha.2 / ddefc45fbc7f8e46dd73185e68295696d1297887。

### 文件所有权和禁止事项

仅可新增/修改：

1. services/dsh-gateway/model-validation/ 下的隔离实现、构建辅助、fixture 和测试；
   生成 bundle、缓存、执行记录放 ignored 临时路径，不进提交。
2. docs/tasks/S6-dsh-model-offline-cursor-report-20261013.md（你的证据回报）。

不得修改 apps/api 生产源、apps/web、现有共享 contracts/baseline/ADR、任何 migration、
manifest/lock、既有 Gateway/forwarding 源码或产物。Python 现有类型/测试可只读复用。
不写 DSH upstream，不更新其 checkout，不伪造新产物为旧 hash。
需要范围外修改时，提交具体差额给 Codex，不自行扩范围。

先记录 git status 的每个既有改动并验证保存清单。31 个 W04 冻结候选保持未暂存；
主仓库 66 个保护文件不动。其既有审批拒绝不能绕过。不得 reset、clean、add -A、
amend、rebase、push、PR，也不得把新旧整棵开发树复制到运行环境。

不读取真实 Key/token/密码、环境文件敏感值、账户配置或原始真实请求/响应；
不使用聊天中暴露过的凭据。禁用 DSH 默认环境/用户目录发现，只用虚构 canary 凭据。
不连接现有数据库、API、浏览器或模型供应商；不部署、不迁移、不调整配额/权限，
不打开业务入口、不重启/停止任何既有服务。禁止以健康检查之名发送真实请求。
不把本次真实 unknown 释放、改成成功或再提交；测试窗口和剩余额度不因本实验改变。

### 先完成可执行前提

只读核对官方 checkout origin、tag、HEAD、dirty 状态，以及入口实际依赖闭包。
先检查本机可用 Node、已批准构建器、架构及冻结依赖缓存，记录真实版本/来源/hash。
不要将 Windows 二进制在 Mac 存在误当成可执行工具。只允许复用已有锁定材料，
必要时在临时目录离线恢复；不联网安装、不改锁、不用未锁定工具替代。
依赖缺件时精确报告包/版本/完整性要求/目标架构，停在该前提，不声称测试通过。
新的完整 LLM 闭包不等于旧 13 包 ToolRuntime 闭包；单独列出差异及 license。
已只读找到工程 pnpm-lock 中的 rolldown 1.2.9 和对应 darwin-arm64 1.2.9 已安装包；
它们可作为本次已有锁定材料的离线构建候选。能否正确编译 DSH 尚未验证，不能预报通过。
既有 esbuild 0.28.1 的 Windows 二进制不能冒充 Mac 工具；使用 Rolldown 形成的实验 bundle
也不得冒充既有 Gateway 的正式 esbuild 产物，必须记录实际工具和来源差异。

建立全新隔离 runner，导入 DSH 前安装拒绝真实网络的 guard 和内存 fetch fixture。
先证明意外网络在连接前被阻断，再运行适配器。清空继承环境，以参数指定临时文件目录，
不覆盖 HOME/CODEX_HOME，不装载真实 settings、credentials-local、Agent loop 或 request extensions。
不需要真实监听端口、Docker 或数据库。隔离无法验证时停止执行，不临时放宽网络权限。

### 实现与复现

使用真实 DSH 公有 LlmRuntime 和 DeepSeekAdapter，prepareCall -> one-shot stream；
固定 Chat Completions、thinking disabled、off、零重试；完整聚合 SSE，并显式记录这与
生产 stream:false 不兼容。不能改 DSH Core，也不能 mock 整个适配器。

连接 Probe 和 Analyst 共享配置/凭据/同一个执行模块。Probe 只要求完整非空文本；
Analyst 在消费侧调用原有 Python AnalystResponse 验证与 canonical hash。
不新建宽松业务模型，不在 prompt 内做权限决定，不写 Proposal/Draft。

先给出两个确定性失败复现：

- 基于当前代码，完整文本连接响应不能通过统一 AnalystResponse 校验；这证明耦合，
  不证明它就是此次真实 unknown 的根因。
- 基于当前代码，至少两类不同已知 fixture 错误最终压成 unknown；明确指出具体分支。

复现必须来自当前真实代码路径/现有 validator，必要时用隔离 Python runner；不得改旧代码
或伪造失败。随后用同等 fixture 证明新实验结果区分传输、业务结构与 usage，
并逐项跑合同 D01..D12。故障时禁止改提示词反复试模型；没有任何真实调用。

总时限必须覆盖 preparation、credential resolver 和整个流，取消/超时要阻止迟到继续发送。
使用公有假凭据 resolver、固定虚构 user ID、临时文件索引和空 extensions。
假 credential resolver 卡住的用例也要验证总时限与零后续发送，不能只测 stream idle。

重复/并发、同键不同请求、准备后配置改变、owner/generation 交叉、结果保存失败、
迟到结果都必须纳入测试。所有发送次数按真实 stub fetch 入口计数；
提供分别独立的 401/403/429/5xx/超时/断流证据。只证明“至多一次尝试”，不声称外部 exactly-once。

### 交付与停止

相关离线验证、文档/基线检查和 git diff --check 完成后，显式逐路径暂存，仅提交上述范围。
先审 staged names 和完整 staged diff，再做本地 checkpoint；提交后重核 protected hashes、
W04 未暂存状态及没有本任务遗留进程。禁止推送或部署。

回报必须包含：

- STATUS 只用 PASS / PASS_WITH_LIMITATIONS / FAIL；阻塞另列，不另造成功状态。
- 开始/结束完整 SHA、分支、文件清单、diff 范围、DSH commit/入口及实际依赖闭包。
- 两个失败复现的命令、退出码、具体断言；D01..D12 每行期望/实际/发送次数/证据位置。
- mock 边界：真实 DSH 源码执行 + synthetic HTTP/SSE；实际外网 0，真实账本变更 0。
- Node/构建工具/宿主架构和产物 hash；只验证到 Mac 时不声称 Linux ARM/AMD 通过。
- stream、资格门槛、错误/usage/账本、跨进程安全与依赖包装差额，给出最小生产映射建议，
  不修改生产契约或数据库，不把离线回执当真实接入成功。
- 开发完成、离线测试通过、已部署、真实链路通过、客户可交付分别列出。
  本任务后三项均为未执行/未通过；真实 Draft 刷新与重启持久性不属于本实验已验证事项。

同根因连续两次失败时保留日志和最小复现，停止无依据重试并升级 Codex 审查。
任务结束等待 Codex 代码与证据审查，不自动进入生产集成、前端、迁移或发布。

回滚：不接入实验，停止仅本任务创建的进程，保留现服务和全部数据。
需要撤回实验代码时，仅对本任务白名单文件做补偿提交；不 reset/clean，不动其他工作。

## Codex 交接记录

本任务包由 Codex 制定，不代表 Cursor 已接收或正在执行。正式转发后，Cursor 回报开始 SHA
和 writer 接管，再由 Codex 维护状态。前端继续由 Codex 唯一负责；本轮没有前端修改项。
