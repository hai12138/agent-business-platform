# DEMO-19 — Analyst 输出上限与截断结果分类执行记录

TASK: DEMO-19；STATUS: 19P 登记中。依据 [CR-DEMO-19-ANALYST-OUTPUT-001](CR-DEMO-19-ANALYST-OUTPUT-001.md)
（Human 2026-10-22 批准 A+C）。基点 `release/v1` @ `fc4ce9f`，任务分支 `codex/demo-analyst-output-20261022`。

## 拆卡

每卡最多约 8 文件/300 行，前卡合入后才开始后卡；敏感路径改动由原 gate 给出 NEEDS_DECISION 并停止审查。

| 卡 | 范围 | 验证 |
| --- | --- | --- |
| DEMO-19P | 批准 CR、合同修订、本记录与队列 | baseline、原 gate（敏感路径，需 Human 审查） |
| DEMO-19A | `provider_boundary.py`、`configured_model.py` 的 Analyst 上限与预留估算 65536；历史 32768 准入仍可读；对应测试改写并新增兼容测试 | 定向 pytest、ruff/mypy、原 gate |
| DEMO-19D | DSH bridge maximum-reasoning 上限常量 65536，原脚本重建 bundle，私有制品哈希登记；host 回归 | DSH host 回归、固定 pin 合成链 |
| DEMO-19C | `dsh_offline.py` 精确识别完整、已计量的 `max_tokens` 截断，返回平台 `content_rejected/truncated` 判定；`AnalystContentRejection.code` 增加 `truncated`；页面提示 | 先红后绿、全部负例保持 unknown、Web 检查 |
| DEMO-19R | 最小 API 部署（含兼容回退制品验证） | 需 Human 另行批准；无代发真实调用 |

## C 的实现位置

DSH 对 `finish_reason≠stop` 不做内容校验，回执为 `content_state=invalid`、`error=invalid_content`。
平台在 `dsh_offline.py` 已核对的完整回执上增加唯一的新分支：仅当回执满足 CR 列出的全部条件时，
以平台判定 `{"kind":"content_rejected","code":"truncated","problems":[]}` 作为结果输出，按原用量计量，
由既有 `provider_service` 结构化失败路径写入 `analyst_output_truncated`。该判定不含任何模型文本；
其它情况完全沿用原映射。DSH bundle 仅为 A 修改上限常量。

## 证据与边界

触发证据：2026-10-22 同一会话三次调用均 `finish_reason=max_tokens`、`usage_state=reported`、
`dispatch_count=1`、约 150–158 秒，回执 unknown，草稿 workflow 为空。仅读取私有封闭枚举诊断与计数。
不迁移、不改既有回执；不发起真实调用；部署另批。

## DEMO-19A

19P 已合入 `4ec0676`。`provider_boundary` 新增新准入上限 65536 与历史 32768 两个具名常量，
Analyst profile 只接受二者之一；`configured_model` 的新准入 `max_tokens` 与预留估算均使用 65536。
原执行配置/预留断言改写为新值，新增两值均可读回、其它值（1、32767、32769、65535、65537、131072）拒绝的测试。
DSH wire 与 PG 集成测试中显式构造的 32768 准入属于历史值，仍然有效；与固定 bundle 一起在 19D 同步。

## DEMO-19C

19A 已合入 `2937d6d`。19D 按 Human 选择的方案 1 推迟到部署卡：固定 bundle 的锁定构建工具仅含
win32-x64 rolldown 绑定，本机不能重建，DSH 制品与启动配置的重建登记归入单独的 19R 部署批准。

`dsh_offline` 在原回执身份、快照与派发核验之后识别唯一的截断情形：maximum-reasoning、单次发送、
传输完整、`finish_reason=max_tokens`、内容无效且无输出、错误恰为 `content/invalid_content`、无输出哈希；
随后仍由原用量证明计量。平台输出闭集判定 `content_rejected/truncated`（`AnalystContentRejection.code`
新增 `truncated`），由原结构化失败路径写入 `analyst_output_truncated`，提示简化或分步描述，不含模型文本。
新增 16 项测试：正例（回执 passed、真实用量计费、无提案、Draft 不变、无文本泄露）；14 项负例
（其它停止原因、传输/内容/错误/输出/用量/快照异常）仍为 unknown 并保留 generating Turn；
零发送保持原 blocked 失败；非最高 profile 不适用。先红 1 项后全部通过，相关回归 232 项通过。
Web 不解码 rejection 码，失败 Turn 沿用原提示和助手消息显示，无 Web 改动。

## DEMO-19D

19C 已合入 `890d239`。更正：仓库 `pnpm-lock.yaml` 已锁定 `rolldown@1.2.9` 及其 darwin-arm64 绑定；
用原 `build.mjs` 与上游固定源码在本机重建原 bridge，得到与运行中 bundle `77feafa…` 逐字节相同的产物，
因此无需新依赖或其它平台。`bridge.ts` 仅把 maximum-reasoning 上限 32768 改为 65536（上界校验，历史值仍可）。
从任务 worktree 根重建的新 bundle 与原 bundle 只差该一行，sha256 `ca168984dc2d5ab76aa08c3c2a38f2f3bc0bee3ae4ced326c0d56b37b1c6b7d1`。

host 回归：原 16 项在旧 bundle 全过；新路径改为 65536 并新增 H17（32768 与 65536 均单次发送且有效、
65537 与非最高 393217 拒绝且零发送），旧 bundle 先红 6 项，新 bundle 17/17 通过。API DSH 测试主用例改 65536，
原宿主集成测试 ID 不变改用 65536，另增 32768 历史准入用例；OS deny-network 固定驱动下 526 项通过，聚焦 3+5 项通过。
原 gate 首次 FAIL 因参数化改名了两条仅驱动可跑的存量 ID，已恢复原 ID，未删除或放宽断言。
第二次 FAIL 为新增历史用例仅驱动可跑；经 Human 选择按 DEMO-17B2 先例标为 integration，驱动下单独运行通过。
新 bundle 未写入私有运行制品；替换与登记在部署卡执行。

## K00 启用验证 — 2026-10-23

STATUS: PASS_WITH_LIMITATIONS。按 Human 最新 K00 授权完成本主题最小本地启用，复用19A/C/D，未重写上限修复。
实际API/Web来源 `806174c`，运行manifest固定19D bundle `ca168984dc2d5ab76aa08c3c2a38f2f3bc0bee3ae4ced326c0d56b37b1c6b7d1`，
runner/validator来自相同archive。新准入65536、历史32768/65536读回、完整计量max_tokens精确截断及其它异常unknown，
在候选与兼容恢复运行包各37项测试通过；未放宽配置/数据库校验，未改变成品Agent profile。
两个配置资格预检、实际启动profile/来源与健康通过，启动供应商调用为零；61表数据摘要完全一致。
兼容恢复7faefac保留65536/截断及新历史读取，仅关闭新题组生成，已准备并预检，尚未进行在线故障恢复演练。
本次没有真实模型调用预算，不宣称真实供应商接受/输出质量或绝不截断；不承诺65536字回答、自动续写/重试。
详见DEMO-17的K00-R记录与当前队列；不开始K01，旧19R准备/失败证据保持原样。
