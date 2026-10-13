# S6-DSH-MODEL-OFFLINE-FOUNDATION-01 回报

基础任务状态：PASS_WITH_LIMITATIONS。整体离线验收：FAIL。E2、E3、E5 仍开放，本回报不把离线合同标成通过。

Cursor 仍是隔离后端的唯一 writer。契约、前端和审查仍由 Codex 负责。开始 HEAD 为 `e5030e8dfa7ea14ed42d76bf6e15e88f9d66e268`。`33fead2..e5030e8` 只有两份 Codex 文档。结束 SHA 见本回报提交。31 个 W04 文件保持未暂存。没有部署、重启、真实请求，也没有修改 API、数据库、权限或配额。

## 身份

- 任务：S6-DSH-MODEL-OFFLINE-FOUNDATION-01
- 分支：`codex/deepseek-connection-20261012`
- DSH：`ddefc45fbc7f8e46dd73185e68295696d1297887`，未升级
- 宿主：Darwin arm64，Node `v24.19.0`，Rolldown `1.2.9`，TypeScript `6.0.3`。不证明 Linux
- 启动器：`/usr/bin/sandbox-exec -f deny-network.sb`
- profile SHA-256：`5c358b8d847211333e7ba22df82d84f796b5f30a41a2682209a949d783adbd08`
- 新产物 SHA-256：`ce4783c95c3b05e6562202442c382a73bab3b6c4a2d8208f006aaaa17321e20d`
- 套件在该边界内退出码 `0`，62 行与期望一致。canary 未出现

## 修复前哈希

对当时产物 `969a4c81…` 计算 `{n: 0.1234567890123456}` 与 `{n: 0.1234567890123457}`，两个 Node 哈希相同：`9185233ffe9ec8cfd3923d535619774fa60cacbfc9e6f07eca1e64de9981590e`。Python `snapshot_hash` 分别是 `d41e76343a18434aef34f165f9b3b290d43b5e9013acc0fa59cdbabec03a5ff9` 和 `9d21c4524e1ec00bd812a1dfd282dca72327c1fc32f2dc5ef6ff10337e480376`。Node 对 `1e16` 的旧哈希是 `3b2cb112e050812d03ee42b0c83897293d662709d335a4f1ce7e59d29de23ac1`；Python 对整数写法 `10000000000000000` 的哈希是 `eeaabeef190f1cc3c67e3f9fb3c801baa5703ab64870a35f3f0d404117cc5c0b`。

## G1

系统边界是 `sandbox-exec` 的 deny-network profile。语言补丁只计诊断次数，不再提供 `established`，也不再给子进程注入 `--import`。导入 DSH 之前，`fetch` 被设成拒绝；直接运行 `run-offline.mjs` 时回环探测得到 `ECONNREFUSED`，进程退出码 `1`，`imported` 为 false，没有进入构建。

| 行 | 期望 | 实际 | 退出 |
| --- | --- | --- | --- |
| G1-missing | 启动器不存在时不启动、不写导入标记 | started false，marker false | 该行通过；随后继续检查真启动器 |
| G1-deny-start | 拒绝执行时非 0，且不写导入标记 | code 71，marker false | 71 |
| G1-standin | 替身投递 0；TCP/UDP/HTTP/Worker/named-import 子进程为 EPERM；Python `-S` 的 TCP/UDP errno 为 1；DNS 不是成功 | deliveries 0；tcp/udp/http/worker/child 均为 EPERM；python tcp/udp 均为 1；dns 为 ECONNREFUSED | 0 |
| G1-entry | 没有 EPERM 时不导入 | 边界外实际 ECONNREFUSED，imported false | 1 |
| G1-launcher | 套件只在 profile 内启动 | suite_exit 0 | 0 |
| D11 | 无补丁子进程的 TCP/UDP/HTTP 为 EPERM，file 与 302 被拒绝 | 与期望一致；本行模拟发送 1 | 套件内 |
| A12 | 不带 NODE_OPTIONS 的 named import 子进程为 EPERM，装饰器元数据仍在 | child EPERM，markers true，TypeScript 6.0.3，eventsource-parser 3.1.0 | 套件内 |

`dns.resolve4` 在禁网内返回 `ECONNREFUSED`。验收依据是同一端口的替身收到 0 个包，以及 TCP/UDP/HTTP 的 `EPERM`。单独的 `ECONNREFUSED` 不是禁网证明。没有对公网做探测。

## G2

Node 不再格式化数字。请求、快照和 `{output}` 都把 IEEE 位交给现有 `snapshot_hash`，由 Python 生成唯一哈希。NaN、Infinity 和循环引用在发送前拒绝，不折成 null。

| 行 | 期望 | 实际 | 发送 |
| --- | --- | --- | --- |
| G2-numbers | 两个邻近浮点不同，且各自等于 Python；`1e16`、正负指数、负零、Unicode、嵌套 input、完整 request 和 output 也等于 Python | distinct true，matched true，request true，output true | 0 |
| G2-reject | NaN、Infinity、循环引用被拒绝；`runModel(null)` 和含 NaN 的上下文是 invalid_config | 六项均为期望值 | 0 |
| G2-conflict | 同一 execution_id、上述两个不同 context，返回 idempotency_conflict | code idempotency_conflict，output null | 新增 0 |
| A10 / D12 | 原互操作断言仍通过 | numbers、unicode、rejected、equal 均为 true；gaps 1 | 0 |

## 仍开放

- E2：发送前和校验后的最终授权边界未改。
- E3：deadline 仍可能等待不响应的 fixture；外部取消与 timeout 的区分未改。
- E5：超限是否可称 complete、空 body 与 `[DONE]` 的区分未改。
- 一次 Darwin arm64 通过不证明 Linux。
- 基础通过不是整个离线合同通过，也不是真实接入或客户交付。

## 五项状态

- 基础开发：禁网启动器和 Python 哈希已提交
- 基础离线测试：G1 负向退出码 1 与 71；边界内套件退出码 0
- 整体离线验收：FAIL
- 已部署：未执行
- 真实链路通过：未执行，未通过
- 客户可交付：未执行，未通过

基础回报到此停止，等待 Codex 复审。不进入生命周期补丁、集成、前端、迁移或发布。
