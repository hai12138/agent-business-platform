# S6 DSH 离线审查与 Codex 修复

TASK: S6-DSH-MODEL-OFFLINE-CODEX-REPAIR-01
STATUS: PASS_WITH_LIMITATIONS（原候选复审 FAIL；Codex 修复后的离线验收通过）

## 授权、基准与范围

2026-10-13 用户明确要求本次若仍不通过，由 Codex 直接修复，不再转发 Cursor。
随后明确后续产品前后端均由 Codex 完成。Cursor 已回报停止且无在途工作；从本任务起
Codex 是实现、契约及审查唯一负责人。内部并行仅按不重叠文件分配；发布与迁移本轮无执行者。
该最新授权替代此前文档中的 Cursor writer 分配，不改变离线 CR 的产品和运行边界。

开始 SHA：2c1f2f9a9da523655e10518ee5807f60e66eda37。
分支：codex/deepseek-connection-20261012。
允许文件：services/dsh-gateway/model-validation/ 的实验实现及回归测试；本任务记录。
保护：主仓库既有 66 个文件、开发树 31 个 W04 候选；开工逐一 SHA-256 对照一致，未暂存。
不改前端、生产 API、数据库/迁移、账户/权限、配额、真实账本、共享合同或 DSH Core；
不部署、不重启、不联网安装、不发真实供应商请求。不把 source 树整体加载运行环境。

依据：AGENTS、baseline README/Architecture/Tech Stack/Dependency/Execution/V1 DoD、
CONTEXT、PROJECT_STATUS（历史索引，内容未反映最新开发）、ADR 0002、
CR-S6-DSH-MODEL-001-offline、dsh-model-execution.offline.v0、R1审查和基础任务记录。
最新用户授权 > 当前接手事实；其余遵循 P0/ADR > Figma > 合同 > 代码 > fixture。

## 复审与实现裁决

基础 G2 仍 FAIL：独立反例退出 1，数字 1 与 {$f: IEEE文本} 碰撞，__proto__ 字段丢失；
1e16、负零与实际 JSON 字节经 Python json.loads 后的 snapshot_hash 不一致。
G1 的系统 deny-network 方向保留，但裸端口9探测不能作为可信入口；UDP意外成功会悬挂。
既有 E2/E3/E5 仍开放。遵照前次升级审查结论，按机制修复而非继续堆叠数值特例：

- 严格纯 JSON 校验，实际 JSON 字节交现有 Python snapshot_hash；无自造数字标签。
- 系统禁网先于 DSH 导入且继承后代；只读检查 OS 策略，去掉未知端口探测和监听。
- 从入口计绝对 deadline，监督方独立终止等待，唯一终态提交，迟到回调不得发送或覆盖。
- 准备后的实际发送边界及内容校验/哈希后的消费边界复查同一快照授权。
- 仅已观察的 DSH 正常结束认定 complete；未读完的超限/空 body 保留 unknown。

## 验收和回滚

先保存原候选失败反例，再在系统禁网、清空环境中构建冻结 DSH 并执行原 D01–D12、
返修用例与新增独立回归。对比逐行期望/实际、模拟发送、有限错误、实际边界证据和产物哈希；
保护文件提交前后复核。禁止仅凭总数 PASS。整个离线验收通过后停止，不自动接入生产。

回滚仅为本任务精确文件范围的补偿提交，保留证据；不 reset/clean、改写旧历史或操作运行服务。
生成证据留忽略目录，不提交机器路径、原始响应或凭据。已部署/真实链路/客户可交付均未执行。

## 完成记录

STATUS: PASS_WITH_LIMITATIONS。本轮离线验收通过；原生产 Provider 缺陷仍存在。

已修改 7 个既有实验文件：canonical_hash.py、isolate.mjs、launch-offline.mjs、os-proof.mjs、
run-offline.mjs、sandbox-worker.mjs、src/bridge.ts；新增 g1-regressions.mjs、g2-regressions.mjs、
http-regressions.mjs、regressions.mjs，以及本记录。没有改生产合同或其他产品代码。

| 证据 | 实测 |
| --- | --- |
| 原候选哈希反例 | exit 1；特殊键两组碰撞，1e16/负零与同字节 Python oracle 不符 |
| 原候选独立生命周期反例 | exit 1；12 项中 8 项失败，含撤销、超时、超限、空 body 和最终 hash 故障 |
| 修复后的完整启动器 | exit 0；96 行逐项期望/实际一致，包含原 D01–D12 与全部返修/新增用例 |
| G1 入口负向 | 缺启动器 0 次启动；启动拒绝71、允许/未知策略均不启动 suite；超时/无close/超限有界停止 |
| G1 实际执行边界 | 固定 deny-network.sb，由 sandbox-exec 建立；Node、Worker、Python及子进程只读查询均 denied |
| G2 | 同 JSON 字节与现 Python snapshot_hash 一致；相邻小数、极值、1e16、负零、Unicode/特殊键及完整 request/output 通过 |
| 特殊键幂等 | $f、__proto__ 两组不同 context 均 idempotency_conflict；新增发送 0 |
| E2 授权 | 发送前撤销为 state_changed/0；validator 期间撤销后 output/hash 均 null |
| E3 时限 | 不响应 abort 的 header fixture 返回 timeout/unknown/1；外部取消 validator 为 cancelled；迟到发送0且不能覆盖 |
| E5 完成语义 | 超限中止与无 body 为 unknown；显式空完成为 complete/invalid；没有把未知当成功 |
| HTTP 补充 | 401/403/500 卡住错误正文仍保留 rejected/status；429 未分类正文超时保留 rejected/429/timeout，不猜 quota |
| 旧终态重读 | 当前授权撤销或超时，新增0、原累计1；原存储回执不变 |
| 语法/基线 | 所有实验 mjs 的 node --check、Python AST、validate_baseline.py、diff --check 通过 |
| 原 Provider R1/R2 | 合成复跑总 exit 1，两个原缺陷仍复现；只证明当前代码缺陷，不能追溯某次真实 unknown 根因 |

各行的原始期望/实际与本次新增发送数在忽略证据目录中；96 是同一套件的行数，
不是96个独立进程，也不是96次真实供应商请求。fixture secret canary 未进入诊断输出。
network-guard 的 blocked=0 只描述诊断补丁计数；本次没有 socket 探测或监听，
不再把未观测的计数器包装成 established=0。实际执行受系统 deny network* 约束，
所有模型响应均来自内存 HTTP/SSE fixture，没有真实模型或账本调用。

### 入口失败与正式回执

修复去除了带空 snapshot_hash 的伪回执。Promise<receipt> 在请求非法、预先取消或
冷 canonical helper 未完成就截止时，以冻结的有限对象 reject：仅 stage=configuration、
code（invalid_config/timeout/cancelled）、dispatch_count=0；不包含 message/stack、正文或凭据。
此时没有 consumeOnce/admission，也不产生正式 receipt。得到真实 snapshot hash 后的错误
按既有 receipt 返回，所有正式 receipt 保留真实64位摘要。测试明确区分 reject 与 resolve，
不能把拒绝包装成 probe_ok；这不新增生产协议或资格。

阶段测试原先依赖同步 hash 恰好在计时之外。现在 header/credential 等极短故障测试明确预热
测试摘要后再触发目标阶段；独立冷 hash 用例仍证明入口即计时、授权未开始且零发送。
并发同键用占位屏障证明实际重叠；取消用进入 credential 的标记固定触发点。没有删减原断言。

### 来源与证据哈希

DSH 保持 ddefc45fbc7f8e46dd73185e68295696d1297887 / dsh-v0.1.6-alpha.2，未修改上游。
环境 Darwin arm64，Node v24.19.0、锁定 TypeScript 6.0.3、Rolldown 1.2.9。
构建闭包记录 73 个源文件和 17 个依赖包；标准 Remote decorator 的三个标记仍在。
独立系统禁网重建到另一个忽略路径，产物逐字节相同（exit 0）。
最终产物 SHA-256：1baf31186a400ebf12742331bf74c20dcc64bb0ec853c22892ae2cbe7453a9fb。
禁网 profile SHA-256 保持 5c358b8d847211333e7ba22df82d84f796b5f30a41a2682209a949d783adbd08。

忽略证据目录：.local/dsh-model-codex-repair-20261013/。

| 文件 | SHA-256 |
| --- | --- |
| hash-before.json | c434efe98c9247742e0feabd7a76e00807b57b1d8baad613bfe1fd8d7d5153bf |
| lifecycle-before.jsonl | ce56d3cd4f182069a819a9d83fe9026d50ae94b59decfbddb4d9ddcdcf3ec68d |
| final-suite.jsonl | 8a7831b6433ff6b76356e6a6a45fcdb01e032671d6ab0cd2249ce134b5b63643 |
| provider-baseline.txt | da510db7e7cc60c161aaedc344905a7b8bb40089b0ea1a71bb14260d128080ba |

可复跑命令（参数由本地已有锁定路径提供，不读取环境敏感值）：

```sh
"$TASK_NODE" services/dsh-gateway/model-validation/launch-offline.mjs \
  "$TASK_ROOT" "$DSH_SOURCE" "$ROLLDOWN_PATH" "$TASK_PYTHON"
```

### 保留边界与下一项

- 开发完成：本轮 Codex 修复完成；离线测试通过：96行通过。
- 已部署：未执行；真实链路通过：未执行/未通过；客户可交付：未通过。
- MALFORMED_RESPONSE 仍是唯一显式映射缺口，有限 internal_error，不隐藏或改称成功。
- 本轮没有独立全库 TypeScript 类型检查、全站前后端测试、浏览器或真实供应商测试；
  实验构建使用锁定 TypeScript 转译，并实际执行冻结 DSH。未运行 Linux ARM/AMD。
- isCurrent 是模拟布尔检查；本轮证明指定发送/消费观察点，不宣称已实现跨进程授权锁。
  生产接入必须复用现有平台授权/账本事务边界，不能照搬 fixture 作为生产安全能力。
- stream:true 离线 wire 不等同当前 stream:false 生产路径；费用、资格、持久化和恢复未接入。
- 下一可验收项是由 Codex 制定生产接入最小契约与兼容映射：沿用现权限、凭据和账本，
  将最小 probe 与 Analyst 结构校验分开，并明确 usage/费用、同键重读和 Gateway 传输。
  完成该审查前不加载运行服务，不开放业务入口，不新发真实请求；不自动续真实测试窗口。

本地 checkpoint 前复核：主仓库66与开发树31个保护文件哈希一致，保护路径暂存数0。
独立静态终审未发现新的明确阻断；本任务完成后停止，不自动进入下一阶段。
