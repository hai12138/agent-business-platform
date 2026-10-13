# S6-DSH-MODEL-OFFLINE-01-R1 返修回报

STATUS: PASS_WITH_LIMITATIONS

Cursor 仍是隔离后端的唯一 writer。契约、前端和审查仍由 Codex 负责。开始 HEAD 为 `b25bb4d2ae583f4d2559d85c54f23918d13f6bab`。`a5029fd..b25bb4d` 只有审查和返修两份 Codex 文档。结束 SHA 见本回报提交。31 个 W04 文件保持未暂存。没有部署、重启、真实请求，也没有修改 API、数据库、权限或配额。

## 身份

- 任务：S6-DSH-MODEL-OFFLINE-01-R1
- 分支：`codex/deepseek-connection-20261012`
- 实现基准：`a5029fd0c4e55bd9fbbdc3b1cb9b89f12a86b33e`
- 开始 SHA：`b25bb4d2ae583f4d2559d85c54f23918d13f6bab`
- DSH：`ddefc45fbc7f8e46dd73185e68295696d1297887`
- 宿主：Darwin arm64，Node `v24.19.0`，Rolldown `1.2.9`。不证明 Linux ARM/AMD
- 装饰器编译：锁定的 TypeScript `6.0.3`，`package.json` SHA-256 `9332e97c30d3e53ed54910b89207ed657fb444066484df6e5b6965bf130865e9`
- 新产物 SHA-256：`969a4c815eaeffa1b79b2cbd89f55a3e40b0a6ac3458e33bedcb9ca5f60daabc`
- 套件退出码：`0`。59 行全部与期望一致。`established = 0`，`blocked = 4`。canary 未出现在 stdout/stderr
- 映射缺口仍只有 `MALFORMED_RESPONSE`，回执码锁定为 `internal_error`

## 修改前失败证据

对当时产物 `0c9b9c7a…` 运行反例，进程退出码 `1`。这些是修复前的实际结果：

| 行 | 期望 | 实际 | 发送 |
| --- | --- | --- | --- |
| A01 | state_changed，not_sent，发送 0 | state_changed，但 transport complete | 1 |
| A02 | 请求模型保持 deepseek-flash | 请求模型变成 deepseek-reasoner | 1 |
| A03 | 两个执行的累计发送各为 1 | 两份回执的 dispatch_count 都是 2 | 合计 2 |
| A05 | timeout，发送 0 | probe_ok，约 162ms 后仍成功 | 1 |
| A06 | 凭据等待超时为 not_sent | timeout，但 transport unknown | 0 |
| A07 | 空内容加 [DONE] 为 complete/invalid | unknown / not_checked / incomplete_response | 1 |
| A10 | `{n:1e-7}` 与 Python hash 相同 | Node `747d6d23b64d1b2d579adb832b44de31c91c875bbef7a8e397f5d183a746b54b`，Python `ff7a1315299260617fe404199e54e6d976a0b03e47da54fccec073c2fa48ff5c` | 0 |

## F1–F8 处置

- F1：请求在校验后深冻结。凭据返回后、`prepareCall` 之前再次检查授权和取消。A01 发送 0。A02 对快照赋值抛错，发出的模型仍是 deepseek-flash。
- F2：每次执行使用独立的 `AsyncLocalStorage` 计数、开关和取消范围。A03 为 `[1, 0]`，取消的一条没有截断另一条。A04 的迟到 fetch 落在旧执行的关闭栅栏上。
- F3：总时限在进入后、第一次 await 之前启动。A05 的初次授权、终态重读和 Python 校验子进程都在 deadline 内返回 timeout，没有超时后的成功。校验子进程在 abort 时被 SIGKILL。
- F4：`network-guard.mjs` 在导入 bundle 之前安装。预检 `net.connect` 使 `blocked` 增加，`established` 保持 0。D11 覆盖 lookup、Resolver.resolve、UDP、file: 和 302。A12 的 Node 子进程打印 `OFFLINE_NETWORK_BLOCKED`。Python 子进程通过 `sitecustomize.py` 拒绝 socket。没有对公网地址做探测。
- F5：不再删除 `@Remote`。TypeScript 6.0.3 发出 `__esDecorate`。实例子上的标记包含 `listProviders`、`listConfigurableProviders`、`remoteDiscoverModels`。版本字符串来自冻结的 `packages/llm/llm/package.json`，SHA-256 `de5bcdaba08adacc725c6df93665ec35dd8b9f6ab7d099e80cfbc2f2bd7af537`，版本 `0.1.6-alpha.2`。
- F6：凭据等待超时且发送 0 时为 `not_sent`。已发送后未确认仍为 `unknown`。空内容加 `[DONE]` 为 complete/invalid，并保留 input 4。缺 `[DONE]` 仍是 `incomplete_response`。响应 262144 字节通过，262145 字节为 `invalid_content` 且底层流 `cancel` 被调用。文本 65536 字节为 probe_ok，65537 字节为 `invalid_content`、output null。
- F7：数字按 Python `json.dumps` 的形式编码。`1e-7`、`1.5`、`1e-6` 和 Unicode 键与 `snapshot_hash` 一致。NaN 被拒绝，不变成 null。
- F8：进入 stub fetch 时立刻 `noteDispatch`，`finishOnce` 在抛错前记录 `dispatch_count`。A09 重读累计发送 1、新增 0。迟到回调不能覆盖终态。依赖按锁文件里的精确版本选择目录，并记录 73 个源码文件的 SHA-256。`eventsource-parser` 为 `3.1.0`。

## 复现命令与退出码

R1、R2 仍使用当前 Provider 代码，退出码 `1` 表示缺陷被复现。

- `reproduce_current.py coupling`：退出码 `1`。模拟发送 1，实际网络 0。完整文本仍是 `provider_response_unproven` / unknown。
- `reproduce_current.py collapse`：退出码 `1`。500 与 429 各模拟发送 1，实际网络 0，两者仍折成 unknown。
- `run-offline.mjs`：退出码 `0`。

下表「发送」是该检查结束时 stub fetch 的计数。各行没有单独进程退出码；任一不一致会使套件退出 `1`。A03 的合计 1 来自 `[1, 0]`。A08 的合计 4 是四次执行各 1 次。A09-sink 的新增发送是 0，累计是 1。

| 行 | 实际（与期望一致） | 发送 |
| --- | --- | --- |
| D01 | deepseek-flash，stream true，thinking disabled，无 Analyst schema，complete，probe_ok，synthetic_transport | 1 |
| D02-text | probe_ok，finish stop | 1 |
| D02-blank | invalid，finish stop | 1 |
| D02-truncated | invalid，finish max_tokens | 1 |
| D02-tool | invalid，finish tool_calls | 1 |
| D03-valid | analyst_valid，kind questions | 1 |
| D03-json | invalid | 1 |
| D03-schema | invalid | 1 |
| D04-swap | 捕获连接仍是 deepseek-flash / thinking disabled | 1 |
| D04-revoked | state_changed | 0 |
| D04-owner | idempotency_conflict，output null | 0 |
| D05-missing | credential_missing | 0 |
| D05-invalid | credential_invalid | 0 |
| D05-cancel | cancelled | 0 |
| D05-hung | timeout，迟到 fetch 0 | 0 |
| D06-401 | auth_rejected，HTTP 401 | 1 |
| D06-403 | auth_rejected，HTTP 403 | 1 |
| D06-400 | invalid_request，HTTP 400 | 1 |
| D06-413 | invalid_request，HTTP 413 | 1 |
| D06-429-rate | rate_limited，HTTP 429 | 1 |
| D06-429-quota | quota_exceeded，HTTP 429 | 1 |
| D06-500 | provider_server_error，HTTP 500 | 1 |
| D06-503 | provider_server_error，HTTP 503 | 1 |
| D07-headers | timeout | 1 |
| D07-idle | timeout | 1 |
| D07-total | timeout | 1 |
| D07-closed | incomplete_response | 1 |
| D07-malformed | internal_error，缺口 MALFORMED_RESPONSE | 1 |
| D08-ok | probe_ok，usage reported，input 4，error null | 1 |
| D08-missing | probe_ok，usage unavailable | 1 |
| D08-invalid-usage | probe_ok，usage invalid，数字 null | 1 |
| D08-bad-content | invalid，usage reported，invalid_content | 1 |
| D09-repeat | 终态重读 probe_ok | 0 |
| D09-conflict | idempotency_conflict，output null | 0 |
| D09-concurrent | winners 1 | 1 |
| D09-oneshot | 第二次 INVALID_PREPARED_CALL，总发送 1 | 1 |
| D10-pending | duplicate_in_flight，unknown，output null | 0 |
| D10-sink | internal_error，complete | 1 |
| D10-late | 未覆盖，hash 相同 | 0 |
| D11 | dns 与 udp 被阻断，file 与 302 被拒绝，established 0，blocked true | 1 |
| D12 | hash 相等，gaps 1 | 0 |
| A01 | state_changed，not_sent | 0 |
| A02 | 模型 deepseek-flash，快照冻结 | 1 |
| A03 | counts [1, 0]，probe_ok 与 cancelled | 1 |
| A04 | 前一次 not_sent/0，下一次发送 1，迟到回调被旧栅栏挡住 | 1 |
| A05-entry | timeout | 0 |
| A05-reread | timeout | 0 |
| A05-validator | timeout | 1 |
| A06-credential | not_sent，timeout | 0 |
| A06-inflight | unknown，timeout | 1 |
| A07-empty | complete，invalid，usage reported，input 4 | 1 |
| A07-closed | incomplete_response，unknown | 1 |
| A07-tool | invalid，tool_calls | 1 |
| A08-boundary | 262144 通过，262145 为 invalid_content 且已 cancel；65536 为 probe_ok，65537 为 invalid_content | 4 |
| A09-sink | 重读累计 1，新增 0，duplicate_in_flight | 1 |
| A09-late | 新增 0，未覆盖，hash 相同 | 1 |
| A10 | 数字与 Unicode hash 一致，NaN 被拒绝 | 0 |
| A11 | 额外字段、缺失字段、整数边界都是 invalid_config | 0 |
| A12 | 子进程 OFFLINE_NETWORK_BLOCKED，Remote 标记在，`__esDecorate` 在，TypeScript 6.0.3，eventsource-parser 3.1.0，源码哈希齐全 | 0 |

## 仍然成立的界限

- 一次 Darwin arm64 通过不证明 Linux ARM/AMD。
- wire `stream: true` 不是当前 Python `stream: false` 路径。
- `MALFORMED_RESPONSE` 继续作为显式映射缺口，回执是 `internal_error`。
- 进程内至多一次 stub 发送不证明外部 exactly-once。
- R1/R2 不证明某次历史真实 unknown 的根因。
- 离线回执不是真实接入成功。

## 五项状态

- 开发完成：隔离返修已提交
- 离线测试通过：修改前反例退出码 1；修复后套件退出码 0
- 已部署：未执行
- 真实链路通过：未执行，未通过
- 客户可交付：未执行，未通过

返修回报到此停止，等待 Codex 复审。不进入集成、前端、迁移或发布。
