# S6-DSH-MODEL-OFFLINE-01 离线证据回报

STATUS: PASS_WITH_LIMITATIONS

Cursor 是隔离后端的唯一 writer。契约、前端和审查仍由 Codex 负责。开始时 HEAD 等于任务包基准，24a7180..HEAD 只有 Codex 的三份任务包文档。31 个 W04 冻结候选在提交前后都保持未暂存。没有部署、重启、真实请求，也没有修改 API、数据库、权限或配额。

## 身份

- 任务：S6-DSH-MODEL-OFFLINE-01
- 分支：`codex/deepseek-connection-20261012`
- 工作树：`.local/deepseek-test-activation-20261012/source`
- 开始 SHA：`c443f8bd7aeaabd68b9d2261197ed97884ec1f4b`
- 结束 SHA：见本回报提交
- 平台代码基线：`24a71806db7896c7ae421f2338df3c850b87108d`
- `24a7180..开始 SHA`：仅 `c443f8b docs: define offline DSH model reuse contract and Cursor task`，文件为契约、CR 和 Cursor 任务书
- DSH：tag `dsh-v0.1.6-alpha.2`，commit `ddefc45fbc7f8e46dd73185e68295696d1297887`，checkout 干净，`lib/` 未构建
- 入口：`@deepseek-ai/dsh-llm` 的 `LlmRuntime`，`@deepseek-ai/dsh-llm-deepseek` 的 `DeepSeekAdapter`，源码 `src/index.ts`
- 调用形状：`prepareCall` 后一次 `prepared.stream`；Chat Completions；thinking disabled；reasoning off；retry maxRetries 0；wire `stream: true`
- 宿主：Darwin arm64，Node `v24.19.0`（Codex primary runtime）。这不是 Gateway 钉住的 Node，也不证明 Linux ARM/AMD
- 构建：Rolldown `1.2.9`，`package.json` SHA-256 `82264b9e512f39e5205154c4759be2a05e24913c9688391535f76ff0a396f39c`
- 绑定：`@rolldown/binding-darwin-arm64@1.2.9`，二进制 SHA-256 `6c530f1a82893925f733d1ba412c323684fa3e524a8aa6cbb2cb4aa04937abaa`
- lock 完整性：rolldown `sha512-hx/Pv0N1haXRb11qkfnK5MXB/iqr7i0yjWQqmO9uHqZpBgQSqzc8UsSnEpalsh+j1I8qQ2CkXAkJC8Br3dKSlg==`；darwin-arm64 `sha512-IwhlH3qK5urrY8hZiEgGkHKEFN901p/p2bjxCxJlr4GyNnF7wYpUvK+Y43uaRYuC4hpfjzbR3SJC3arX1jGvmw==`
- 产物：`.cache/model-offline.mjs` SHA-256 `0c9b9c7a0b022b037cf7f0ee3a2510d42644723b49635bdb65dbce2e968b221f`。`.cache/` 被忽略，不进入提交
- Python：工作树外的 arm64 venv，CPython 3.12.7，pydantic 2.13.5。路径只由运行参数传入，不写入提交文件
- 套件退出码：`0`。stdout/stderr 均未出现 canary。`network.connections = 0`。`mappingGaps = ["MALFORMED_RESPONSE"]`

## 允许写入的文件

- `services/dsh-gateway/model-validation/build.mjs`
- `services/dsh-gateway/model-validation/isolate.mjs`
- `services/dsh-gateway/model-validation/reproduce_current.py`
- `services/dsh-gateway/model-validation/run-offline.mjs`
- `services/dsh-gateway/model-validation/src/bridge.ts`
- `services/dsh-gateway/model-validation/validate_analyst.py`
- `docs/tasks/S6-dsh-model-offline-cursor-report-20261013.md`

## 依赖闭包

构建解析器实际记入的包，版本与 `package.json` SHA-256：

| 包 | 版本 | license | package.json SHA-256 |
| --- | --- | --- | --- |
| `@deepseek-ai/dsh-llm-deepseek` | 0.1.6-alpha.2 | MIT | `713a40c700126f53c41b7a3ca4a86eebda72c89b02a99af81c53838d1efde0f9` |
| `@deepseek-ai/cordis` | 4.0.2 | MIT | `8b38780c3a8e5de57f9ad98219bfd6b8fb7877829a1b84e1e987926f32f2dae9` |
| `@deepseek-ai/dsh-llm` | 0.1.6-alpha.2 | MIT | `de5bcdaba08adacc725c6df93665ec35dd8b9f6ab7d099e80cfbc2f2bd7af537` |
| `@deepseek-ai/cosmokit` | 1.8.3 | MIT | `107da8ad972f40a836e52acfe1f22ca418ba759b966ed02c2693e6c942a6ef72` |
| `@deepseek-ai/dsh-anonymous-user-id` | 0.1.6-alpha.2 | MIT | `91818438d5af43778cb5b343eec3f972746b680d2ad9af047d6735819311bf3e` |
| `@deepseek-ai/dsh-launch-environment` | 0.1.6-alpha.2 | MIT | `7306bd46bff89ed792200c33e7021306f9b03f74a553f7c115e38755bb4eded4` |
| `@deepseek-ai/dsh-util-values` | 0.1.6-alpha.2 | MIT | `1f6344bac52216155cf2240b608cb7e25240e34cc459b02dd3f051c2118e8252` |
| `@deepseek-ai/dsh-typert-protocol` | 0.1.6-alpha.2 | MIT | `60421cb43cfd055aa8bead2ca182ed120091a8b7f1162e699d511f4d238c001a` |
| `@deepseek-ai/dsh-attachment` | 0.1.6-alpha.2 | MIT | `fc7fff60b2e82edf4f0e45aa7f42bee2358b2dce8901df98053a1191e831f8bb` |
| `@deepseek-ai/dsh-atomic-write` | 0.1.6-alpha.2 | MIT | `6e5417c09b9da7d6d5d20232ee0fe6f9647f1142e97d909c0a61986f623a4cf4` |
| `@deepseek-ai/dsh-home-paths` | 0.1.6-alpha.2 | MIT | `884ac40f25a7a089709046941c8dedb8b49bfbb22a98fdd8d2a9f930a15c1a25` |
| `@deepseek-ai/dsh-brand` | 0.1.6-alpha.2 | MIT | `7843012a2b87b03d17e13392bc72487f568f986854a132187d9f1f1c34ef1094` |
| `@deepseek-ai/dsh-util-crypto` | 0.1.6-alpha.2 | MIT | `88e6d3826d74d608d0916577de8c1ef100c3425351107872936af5de57fb8fff` |
| `@deepseek-ai/dsh-timeout` | 0.1.6-alpha.2 | MIT | `19880fc0be14353f11a2833774e4ea4be6bc4d94ba158eabd526d68d78e76dc1` |
| `@deepseek-ai/dsh-credentials` | 0.1.6-alpha.2 | MIT | `7310d5dbcc9859319f5a33b97e14859f974587d66172bce8984c193e0fba7e89` |
| `@deepseek-ai/schemastery` | 3.18.2 | MIT | `5f789ce810205bcfe3c5f9c6b22f5cdd3adeadc55220d57d5a903165b1e4ec38` |
| `eventsource-parser` | 3.1.0 | MIT | `dc49a3ed4248062335c63998cc4c2bc5e6cb7f2411d1c1a6dadb35d029f7e8bb` |

本闭包没有 zod。配置校验走的是 schemastery。npm 包来自 DSH checkout 的 `node_modules/.pnpm`。

## 两个当前代码失败复现

解释器是上面的 arm64 venv。`PYTHONPATH` 只有本工作树的 `apps/api`。退出码 `1` 表示当前缺陷被复现；`2` 表示没有复现。两条都是 `1`。它们证明当前耦合和 unknown 折叠，不证明某次历史真实 unknown 的根因。模拟连接是内存 socket，`socket.create_connection` 被替换成断言失败，实际网络发送为 0。

### R1 coupling

命令：

`PYTHONPATH=apps/api <arm64-venv-python> services/dsh-gateway/model-validation/reproduce_current.py coupling`

退出码：`1`

- 期望：完整文本在不经过 AnalystResponse 时可以成为 probe_ok
- 实际：`prepare_request` 嵌入 `questions` 和 `interview`，`stream` 为 `false`
- 直接 `TypeAdapter(AnalystResponse).validate_python("OK")`：`rejected:model_attributes_type`
- `generate_with_usage`：`provider_response_unproven`，`outcome_unknown=true`
- `ProviderExecutionService.execute` 的诊断表达式：`status=unknown`，`diagnostic=unknown`
- 模拟发送：`1`
- 实际网络：`0`
- 分支：`deepseek_protocol.prepare_request`；`provider_http.py` 305–320 把校验失败收成 `provider_response_unproven`；`service.execute` 331 及 diagnostic 的 else

### R2 collapse

命令：

`PYTHONPATH=apps/api <arm64-venv-python> services/dsh-gateway/model-validation/reproduce_current.py collapse`

退出码：`1`

- 期望：HTTP 500 与 429 保持不同的 provider/http 分类
- 实际：两者都是 `[provider_response_unproven, outcome_unknown true, status unknown, diagnostic unknown, sends 1]`
- 模拟发送：`2`（每个状态 1 次）
- 实际网络：`0`
- 分支：`provider_http.py` 非 200 的共享 `provider_response_unproven`；`service.execute` diagnostic else `unknown`

## D01–D12

命令：

`node services/dsh-gateway/model-validation/run-offline.mjs <worktree> <dsh-checkout> <rolldown-1.2.9> <arm64-venv-python>`

套件退出码：`0`。41 行断言全部与期望一致。下表「发送」是该行 stub fetch 入口计数。各行没有单独进程退出码；失败的行会使套件退出 `1`。证据同时在本文件；本地 `.cache/evidence.json` 被 gitignore，不提交。

mock 边界：真实 DSH 源码执行，HTTP/SSE 由进程内 stub 合成。实际外网连接 `0`。真实账本变更 `0`（账本是进程内 Map）。网络守卫在导入 DSH 之前安装，预检 `net.connect` 抛出 `OFFLINE_NETWORK_BLOCKED` 且 `connections` 仍为 0。全程 `network.attempts = 2`：一次是导入前预检，一次是 D11 的 `dns.lookup`。

| 行 | 期望 | 实际 | 发送 | 结果 |
| --- | --- | --- | --- | --- |
| D01 | model deepseek-flash，stream true，thinking disabled，不含 AnalystResponse，含探针提示，complete，probe_ok，synthetic_transport | 同期望 | 1 | 一致 |
| D02-text | probe_ok，finish stop，sends 1 | 同期望 | 1 | 一致 |
| D02-blank | invalid，finish stop | 同期望 | 1 | 一致 |
| D02-truncated | invalid，finish max_tokens | 同期望 | 1 | 一致 |
| D02-tool | invalid，finish tool_calls | 同期望 | 1 | 一致 |
| D03-valid | analyst_valid，kind questions | 同期望 | 1 | 一致 |
| D03-json | invalid | 同期望 | 1 | 一致 |
| D03-schema | invalid | 同期望 | 1 | 一致 |
| D04-swap | 捕获的连接仍是 deepseek-flash / thinking disabled，sends 1 | 同期望 | 1 | 一致 |
| D04-revoked | state_changed，sends 0 | 同期望 | 0 | 一致 |
| D04-owner | idempotency_conflict，output null，sends 0 | 同期望 | 0 | 一致 |
| D05-missing | credential_missing，sends 0 | 同期望 | 0 | 一致 |
| D05-invalid | credential_invalid，sends 0 | 同期望 | 0 | 一致 |
| D05-cancel | cancelled，sends 0 | 同期望 | 0 | 一致 |
| D05-hung | timeout，sends 0，迟到 fetch 0 | 同期望 | 0 | 一致 |
| D06-401 | auth_rejected，HTTP 401，sends 1 | 同期望 | 1 | 一致 |
| D06-403 | auth_rejected，HTTP 403，sends 1 | 同期望 | 1 | 一致 |
| D06-400 | invalid_request，HTTP 400，sends 1 | 同期望 | 1 | 一致 |
| D06-413 | invalid_request，HTTP 413，sends 1 | 同期望 | 1 | 一致 |
| D06-429-rate | rate_limited，HTTP 429，sends 1 | 同期望 | 1 | 一致 |
| D06-429-quota | quota_exceeded，HTTP 429，sends 1 | 同期望 | 1 | 一致 |
| D06-500 | provider_server_error，HTTP 500，sends 1 | 同期望 | 1 | 一致 |
| D06-503 | provider_server_error，HTTP 503，sends 1 | 同期望 | 1 | 一致 |
| D07-headers | timeout，sends 1 | 同期望 | 1 | 一致 |
| D07-idle | timeout，sends 1 | 同期望 | 1 | 一致 |
| D07-total | timeout，sends 1 | 同期望 | 1 | 一致 |
| D07-closed | incomplete_response，sends 1 | 同期望 | 1 | 一致 |
| D07-malformed | sends 1，终止码属于 incomplete_response / transport_error / invalid_content / internal_error | sends 1，known true | 1 | 一致 |
| D08-ok | probe_ok，usage reported，input_uncached 4，error null | 同期望 | 1 | 一致 |
| D08-missing | probe_ok，usage unavailable，usage_unavailable | 同期望 | 1 | 一致 |
| D08-invalid-usage | probe_ok，usage invalid，usage 数字 null，usage_invalid | 同期望 | 1 | 一致 |
| D08-bad-content | content invalid，usage reported，invalid_content | 同期望 | 1 | 一致 |
| D09-repeat | 终态重读 probe_ok，sends 0 | 同期望 | 0 | 一致 |
| D09-conflict | idempotency_conflict，output null，sends 0 | 同期望 | 0 | 一致 |
| D09-concurrent | winners 1，sends 1 | 同期望 | 1 | 一致 |
| D09-oneshot | 第一次发送 1，第二次 `INVALID_PREPARED_CALL`，总发送 1 | 同期望 | 1 | 一致 |
| D10-pending | duplicate_in_flight，transport unknown，output null，sends 0 | 同期望 | 0 | 一致 |
| D10-sink | internal_error，transport complete，sends 1 | 同期望 | 1 | 一致 |
| D10-late | 未覆盖，output_hash 相同，sends 0 | 同期望 | 0 | 一致 |
| D11 | dns `OFFLINE_NETWORK_BLOCKED`，file 与 redirect 被拒绝，connections 0 | 同期望 | 1 | 一致 |
| D12 | canonical hash 与 Python `snapshot_hash` 相等，mapping gap 数为 1 | equal true，gaps 1 | 0 | 一致 |

D07-malformed 的上游码是 DSH `MALFORMED_RESPONSE`。它不在已映射表中，所以记入 `mappingGaps`，回执终止码落到 `internal_error`。这是唯一的映射缺口，D12 的 `gaps: 1` 指的就是它。

D11 的 1 次发送是被拒绝的 302，没有跟随 `Location`。file: 与 http: 在计数之前就被拒绝。

D08-ok 的 input 4 来自 DSH usage 映射：`prompt_tokens 5` 减去 `prompt_cache_hit_tokens 1`。缺失 usage 不补 0。负的 cache 差值不进入整数 DTO。内容失败没有抹掉已报告的 usage。

D09 只证明进程内至多一次 stub 发送。它不证明外部 exactly-once。

## 差额与最小生产映射

这些是观察，不是本任务实施的生产改动。

- 本实验的 wire 是 `stream: true`。当前 Python `prepare_request` 写的是 `stream: false`。两者不是同一条生产路径。
- 连接探针今天会嵌入 AnalystResponse，并把完整文本收成 `provider_response_unproven` / `unknown`。最小映射是：探针不要走 Analyst 校验；Analyst 失败保持内容错误，不要包成 outcome unknown。
- 500 与 429 今天共用 `provider_response_unproven`。最小映射是按 DSH 码分开：401/403 `auth_rejected`，429 用 DSH 的 quota 与 rate-limit 区分，400/413 `invalid_request`，5xx `provider_server_error`。
- `MALFORMED_RESPONSE` 现在变成 `internal_error`。生产映射应给它单独的内容或断流类，不要再掉进 unknown。
- 一次 `prepared.stream` 之后的第二次调用在 fetch 前抛出 `INVALID_PREPARED_CALL`。生产侧应保持这个一次性语义。
- usage 继续按 DSH 的未缓存 input 与 cache 分开，缺项保持 null。
- 离线回执的 `evidence_kind` 固定为 `synthetic_transport`。它不是 ConnectionTest 通过，也不是真实接入成功。
- Rolldown 1.2.9 不能按标准装饰器签名降级 `@Remote`，Node 24 也不能解析该语法。产物只去掉了三处方法装饰器，方法体仍是 DSH 源码。Typert Gateway 的 Remote 标记因此没有注册。生产包装需要真正的标准装饰器降级。
- `attribution.ts` 用 `createRequire(import.meta.url)("../package.json")`。打包后该相对路径指向缓存目录，所以构建时把 `@deepseek-ai/dsh-llm` 的版本 `0.1.6-alpha.2` 内联进产物。
- 总时限覆盖准备、credential 和流。D05-hung 在 credential 返回前关闭栅栏，迟到 fetch 被拒绝。D07-idle 与 D07-total 分别由 DSH idle watchdog 和总时限结束，各只发送 1 次。

## 五项状态

- 开发完成：隔离后端和离线回报已完成
- 离线测试通过：两条复现退出码均为 1，D01–D12 套件退出码为 0
- 已部署：未执行
- 真实链路通过：未执行，未通过
- 客户可交付：未执行，未通过

真实 Draft 刷新和重启持久性不属于本实验已验证事项。

## 停止

本回报之后停止，等待 Codex 审查。不进入集成、前端、迁移或发布。
