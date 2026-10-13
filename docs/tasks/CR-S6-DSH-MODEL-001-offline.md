# CR S6 DSH MODEL 001 离线复用验证

状态：**APPROVED FOR OFFLINE VALIDATION ONLY**。2026-10-13 用户明确同意优先复用当前锁定
DSH，暂不引入 LiteLLM，由 Codex 制定最小契约、前端及审查，Cursor 实施后端离线验证；
不部署、不改配额、不发真实请求。批准的是方案与隔离实验，不是生产接口、账本语义或运行路径切换。

## 基准和事实

- 平台代码基准：24a71806db7896c7ae421f2338df3c850b87108d。
- 运行 API 对照：469a34c60304c1d2ef84870e7ec91229b1f154ee；不加载本实验。
- DSH：dsh-v0.1.6-alpha.2，ddefc45fbc7f8e46dd73185e68295696d1297887。
- ADR 0002 要求平台自有 Gateway、公有接口、Core 不修改；现 Gateway v1 仅覆盖 ToolRuntime。
- CR-S5-RMD-001 A3 和 model-configuration.v2 允许当前受限 Python HTTP Provider 路径。
  本 CR 不将它追溯认定为越权，也不自动撤销它。
- 当前连接与 Analyst 共用 Python Provider 执行链；deepseek_protocol.prepare_request 和
  ProviderExecutionService.execute 都把连接测试与 AnalystResponse 结构验证绑定。
  本次真实 unknown 没有足够诊断证明具体根因，不以假设代替故障证据。

## 批准的最小范围

新增一个独立离线模块，使用锁定 DSH 的公有 LlmRuntime 和 DeepSeekAdapter，验证：
相同配置快照、凭据引用、供应商适配器能同时服务最小连接生成与 Analyst 生成；
每次至多一次模拟发送；完整区分传输、内容验证和 usage 证据。
合同为 [离线执行 v0](../../contracts/dsh-model-execution.offline.v0.md)，执行入口见
[Cursor 任务](S6-dsh-model-offline-cursor-20261013.md)。

仅允许使用本机已有、来源可核验的锁定源码/依赖进行实验。缺少平台构建工具或依赖时，
列出确切缺件并停止依赖该缺件的执行；不联网安装、升级、伪造 pin 或修改上游文件。
新增实验依赖闭包只形成审查候选，不获得生产依赖准入。LiteLLM 不引入，RAGFlow 保留原边界。

Codex 是共享契约和任务文档唯一 writer；Cursor 是本任务隔离后端实现唯一 writer。
本轮迁移和发布均无执行者，因为它们不在授权范围。Cursor 不改前端；Codex 不抢写其实现文件。

## 兼容差额与后续边界

1. 原生 DSH Chat adapter 使用供应商 SSE；现 model-configuration.v2 的 stream:false
   由当前 Python 代码实现为供应商非流式。本实验允许离线研究 SSE 聚合，不能声称两者等价。
2. 最小连接生成不验证 AnalystResponse；业务生成继续使用现有 typed AnalystResponse。
   不能将新的实验结果直接映射成现生产 ConnectionTest.passed 或 runtime_eligible。
3. ProviderCompletion 现有 passed/unknown/blocked 及费用、usage、hash 的联合约束仍有效。
   “收到输出但业务结构无效”和“完整输出但 usage 缺失”需要独立保留证据，不擅自写现账本。
4. 生产替换需另行审查模型配置/凭据/Analyst/新 Gateway 契约、最终安装的数据库 guard、
   Python 到 Node 的认证与凭据交付、出网约束、可复现产物及兼容映射。不得修改旧迁移。
5. 模型设置 UI、Key 持久化、直接显示测试结果、默认模型策略、菜单权限和 admin 产品要求均不变。
   DSH 目录发现、模型元数据、模拟成功均不能代替真实调用或 Proposal/Draft 验收。

上述差额已明确限定在离线研究中，不阻止执行已批准实验；发现新的产品或安全冲突时，
提交具体证据由 Codex 审查，不自行扩展实验或要求用户重新定义已有产品。

## 验证 交付和回滚

先完成无外网、无真实凭据的执行隔离，再运行合同用例，提交逐项期望/实际值、命令退出码、
发送次数、来源哈希、依赖闭包及兼容差额。开发完成、离线测试通过、已部署、真实链路通过、
客户可交付必须分别报告；后面三项本实验均不能声明完成。

运行服务、数据库、历史 unknown、费用预留和旧 Gateway 产物不动。实验产物不得放进运行目录。
回滚为不接入实验候选、停止仅本任务创建的进程；若需撤回代码，用显式文件范围的补偿提交，
保留证据，不 reset/clean 或改写现有历史。到离线回报即停止。
