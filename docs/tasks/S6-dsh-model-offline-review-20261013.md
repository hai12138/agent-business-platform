# S6 DSH 模型离线回报审查

STATUS: FAIL。本次离线验收尚未通过，需要在原批准范围内返修；不进入生产集成。

## 范围与基准

- 任务：S6-DSH-MODEL-OFFLINE-01 的 Codex 代码与证据审查。
- 分支：codex/deepseek-connection-20261012。
- Cursor 开始：c443f8bd7aeaabd68b9d2261197ed97884ec1f4b。
- Cursor 结束、审查代码：a5029fd0c4e55bd9fbbdc3b1cb9b89f12a86b33e。
- 差异恰为其回报的 7 个文件；未发现生产源、迁移或前端越界修改。
- 依据：[已批准 CR](CR-S6-DSH-MODEL-001-offline.md)、[离线契约](../../contracts/dsh-model-execution.offline.v0.md)、
  [原任务](S6-dsh-model-offline-cursor-20261013.md)、[Cursor 回报](S6-dsh-model-offline-cursor-report-20261013.md)、
  AGENTS、baseline README/Architecture/Tech Stack/Dependency/Execution/V1 DoD、ADR 0002。
- 主仓库 66 个保护文件、开发树 31 个 W04 文件内容哈希保持一致，index 为空。
- Codex 只增加本审查和返修指令，未改 Cursor 实现、契约、前端或运行服务。

## 已独立确认的有效证据

缓存 bundle 的 SHA-256 与回报相同：
0c9b9c7a0b022b037cf7f0ee3a2510d42644723b49635bdb65dbce2e968b221f。
这次没有重新构建 bundle，不能据此补认完整可复现构建。

真实 LlmRuntime、DeepSeekAdapter、prepareCall/stream 和官方 SSE 转换确实执行，
不是 mock 整个 DSH。R1/R2 使用当前 Provider 客户端、既有 validator 和诊断表达式；
它们未执行完整 ProviderExecutionService 事务，也不能证明历史真实 unknown 根因。

Codex 在额外的系统级 deny-network 沙箱、清空继承环境和虚构凭据下，复跑同一缓存产物：

| 检查 | 退出码 | 结果 |
| --- | --- | --- |
| isolate.mjs 原套件 | 0 | 41 行断言一致；MALFORMED_RESPONSE 缺口仍为 1 |
| reproduce_current.py coupling | 1 | R1 耦合复现；1 次内存模拟发送 |
| reproduce_current.py collapse | 1 | R2 的 500/429 都折为 unknown；各 1 次内存模拟发送 |
| 独立 adversarial.mjs | 0 | 采集完成，下面 8 个反例与契约不符；此退出码不表示验收通过 |

原套件通过与反例失败可以同时成立：原断言未覆盖必要的状态转换。
本次运行没有实际网络调用许可，未连接运行 API、数据库或供应商。

## 必须返修的发现

以下行号对应 a5029fd；路径前缀为 services/dsh-gateway/model-validation/。

### F1 / P1：快照可变且发送前检查过早

src/bridge.ts:200 只 structuredClone，不冻结；217 在等待凭据之前检查 isCurrent，
251–260 发送前不再检查，290 才检查结果。独立反例：resolver 把当前授权改为 false 后返回，
实际模拟发送 1 次，最后才返回 state_changed；应零发送。
另一个 resolver 能把 snapshot.model 从 deepseek-flash 改为 deepseek-reasoner，实际请求随之改变，
与先前 claim digest 不再一致。应冻结完整请求，并在实际发送边界验证同一快照及取消状态。

### F2 / P1：全局发送状态混入不同执行

src/bridge.ts:30、45–50、275、308 共用 transport.open/simulated；一条执行关闭全局门，
另一条执行也受影响。两个不同 execution_id 同时调用，各只发送一次，但两份回执的
dispatch_count 实测均为 2，违反封闭 DTO 的 0/1。应隔离执行身份、计数、取消及迟到回调。
原 D09 仅测试同键并发；D05-hung 等迟到回调结束后才开始下一条，不能证明交叉执行隔离。

### F3 / P1：总时限不覆盖授权和校验

src/bridge.ts:219 在首次 await isCurrent 后才启动 timer；210 的终态重读也没有总时限。
184 的 spawnSync 无 timeout，阻塞 Node deadline 与同进程测试 watchdog。
独立反例：timeout_ms=10，首次授权等待 100ms，约 103ms 后仍 probe_ok 且发送 1 次。
需从入口计时，覆盖所有 await、校验子进程和返回；不能只依靠 DSH idle timeout。

### F4 / P1：D11 的阻断边界与证据不足

isolate.mjs:7 的 connections 从未更新，133/369 的零值断言为恒真；只拦截部分 TCP、
lookup、HTTP 入口，没有完整覆盖 DNS Resolver/resolve、UDP 或子进程。
32 先导入 DSH、34 才安装 fetch fixture，违反导入前安装约束。
没有证据表明发生过真实出网，但当前计数无法证明没有出网。
需在导入之前建立可验证的拒绝网络边界，并覆盖所有后代进程；禁止通过实际访问外网来验证。
本次 Codex 复跑另加系统级 deny-network，仅保护审查运行，不修复 Cursor runner。

### F5 / P1：冻结源码的构建语义被删除

build.mjs:94 用正则移除三处 @Remote。它们会注册 Typert 方法元数据，并非纯类型注解。
当前进程内 prepareCall/stream 仍有研究价值，但不能据此通过“冻结 DSH 未改”的构建要求。
回报已披露差额，仍需改为保留语义的真实编译；现有锁定材料无法完成时，报告精确缺件并停止，
不能将该硬门推到生产阶段。版本 attribution 内联另需保留与冻结 package 的来源证明。

### F6 / P2：确定性错误仍混入 unknown，超限原因丢失

- src/bridge.ts:229：凭据等待超时，确定发送 0 次，却返回 transport_state=unknown，应 not_sent。
- 178：锁定 DSH 的 EMPTY_RESPONSE 表示已收到 [DONE] 但无内容，不能与 STREAM_CLOSED 混同。
  空内容的完整 SSE 实测 unknown/not_checked，应 complete/invalid，并保留已观察 usage。
- 81、179：响应超过 262144 bytes 的普通 OUTPUT_LIMIT 被 DSH 包成 TRANSPORT，实际得到
  transport_error，未得到契约要求的 invalid_content；底层 reader 也没有在超限分支取消。

这些均已用合成响应复现。不得为修复而放宽断言或隐藏上游真实错误。
MALFORMED_RESPONSE 已按合同显式记录映射缺口，本身不是此次拒收的原因。

### F7 / P2：Python canonical hash 互操作未成立

src/bridge.ts:95 使用 JSON.stringify 数字；合法输入 {n:1e-7} 与 Python 的指数表示不同，
独立比对 hash 不等。isolate.mjs 的 D12 只覆盖字符串 fixture；还缺 Unicode key 排序、
数字边界和非法非 JSON 值的检查。需对完整 request、snapshot 和 output 统一按契约规则处理，
不能让不同输入（如 NaN 与 null）静默合并。不得靠缩窄已有 JSON context 契约规避。

### F8 / P2：失败保存后的发送事实与来源核验缺证

静态确认：isolate.mjs:82 初始化 dispatch=0，100 只在 finishOnce 成功时更新。
sink 失败后 pending 重读会把已发送一次记成零；D10-sink 没重读，D10-pending 用 seed(1) 绕过。
D10-late 直接调用 mock.finishOnce，不等同于真正迟到的执行结果。
另 build.mjs:31–39 按名字取第一个缓存版本，101–106 只记录 package.json hash；应核验
实际选择的精确锁定版本和源码内容。未发现当前选择了错误版本，但现证据不足以证明可复现来源。
这些是静态发现，本轮未把它们冒报为已运行的反例。

## 本地审查证据

独立脚本与结果保留在忽略路径 .local/dsh-model-review-20261013/，不进 Git。
运行参数只从本机传入；文档不保存机器路径或真实配置。

| 文件 | SHA-256 |
| --- | --- |
| adversarial.mjs | cb9942df3f84f305fd9f7454254b0199c00b4d729696c6c52f557694b0a10462 |
| adversarial-results.json | 16d273b8fb4e54111eb50d995415ed53c791f4a8ede75a7a375cda049dc9f50c |
| original-suite.jsonl | 5a8bcc64b06950d67401cbce1bed414d5825301f509cb1e9eb02aa6ca8def82f |
| r1.txt | f265bd3de791dabeda8e298ec86e707e463aa161cdcfe82dd99edb6245f8ae99 |
| r2.txt | c7c3fac84ef43c33b3a976042a45d50f614afa587c1ecbdbf45b7007fab4d321 |

## 结论与下一步

复用锁定 DSH 的方向保留；当前候选存在已证实的契约违例，不能以 PASS_WITH_LIMITATIONS 验收。
不需要用户重新决定已有产品定义。下一步是[同范围离线返修](S6-dsh-model-offline-cursor-rework-20261013.md)，
Cursor 继续是后端唯一 writer；Codex 继续维护契约、前端和审查。没有迁移或发布执行者。

开发：候选已提交、需要返修；离线验收：FAIL；部署：未执行；真实链路：未通过；客户交付：未通过。
回滚无需操作运行系统；保留 a5029fd 和证据，修复只作新增补偿提交，不 reset/clean 或改 W04。
