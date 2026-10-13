# S6 DSH 离线 R1 复审与机制裁决

STATUS: FAIL。R1 修复了部分问题，但离线合同尚未通过；不进入生产集成。

## 身份与验证边界

- 分支：codex/deepseek-connection-20261012。
- 审查范围：b25bb4d2ae583f4d2559d85c54f23918d13f6bab..
  33fead2c693e087ad9ea3d1ea846afa20cead3d2，恰为回报中的 7 个文件。
- 依据：[离线合同](../../contracts/dsh-model-execution.offline.v0.md)、
  [批准 CR](CR-S6-DSH-MODEL-001-offline.md)、[R1 指令](S6-dsh-model-offline-cursor-rework-20261013.md)、
  [前次审查](S6-dsh-model-offline-review-20261013.md)、AGENTS、基线与 ADR 0002。
- 后端唯一 writer 仍为 Cursor；Codex 未修改其代码、合同或运行服务。
- 主仓库 66 个保护文件、开发树 31 个 W04 文件哈希保持一致且未暂存。

Codex 在系统级 deny-network 沙箱、清空继承环境下独立构建并运行。
第一次构建因审查命令给了相对入口被解析成包名而失败；改为原 runner 使用的绝对路径后成功，
这是审查命令问题，不记为候选缺陷。新产物与 Cursor 报告逐字节一致：
969a4c815eaeffa1b79b2cbd89f55a3e40b0a6ac3458e33bedcb9ca5f60daabc。

| 检查 | 退出码 | 结果 |
| --- | --- | --- |
| 独立构建 | 0 | 同源同 hash；未覆盖 Cursor 的缓存文件 |
| 按原环境传递 NODE_OPTIONS 的 59 行套件 | 0 | 59 行一致，唯一 mapping gap 仍为 MALFORMED_RESPONSE |
| 未传 NODE_OPTIONS、仅用 --import 的对照 | 1 | A12 子进程守卫未建立；额外 OS 禁网仍保护本次运行 |
| 独立 boundary.mjs | 0 | 采集完成，以下反例证明合同失败；退出 0 不表示这些反例通过 |

R1/R2 的 Provider 复现脚本本提交未改，本轮未重复执行，保留此前复跑证据。
没有真实模型请求、运行 API/数据库连接、部署、重启或配额变更。

## 可关闭及保留的进展

- F5 构建语义修复：冻结锁文件确有 TypeScript 6.0.3；标准 __esDecorate 和三处真实
  Remote 元数据恢复。独立构建 hash 相同。本轮 Mac 离线构建可认可，非 Linux/生产交付证据。
- F2 的 AsyncLocalStorage 执行隔离、请求深冻结有实质修复；F8 noteDispatch 记录发送事实，
  sink 失败重读累计 1、新增 0 的用例通过。不能因此补认所有交叉时序已覆盖。
- 确实执行冻结 DSH 公有适配器，保留此方向；不引入 LiteLLM，不改 DSH Core。

## 仍阻断的机制问题

以下路径前缀为 services/dsh-gateway/model-validation/，行号对应 33fead2。

### E1 / P1：哈希出现精度损失与输入碰撞（原 F7）

src/bridge.ts:145、151 使用 toPrecision(15)。独立反例中两个不同的合法数值
0.1234567890123456 与 0.1234567890123457 得到相同 Node hash；分别与 Python 基准不等。
10000000000000000 也与 Python 基准不等。完整 requestDigest 因此可能把不同请求认成同一请求。
不能继续通过增加数字特例修复格式；应让现有 Python canonical 实现成为唯一计算者。

### E2 / P1：发送和返回的最终授权边界仍缺失（原 F1）

src/bridge.ts:404–409 的检查后仍经过异步 Context/prepareCall，到 440 发送之间没有检查。
独立反例在第二次检查之后的微任务撤销授权：发送时 current=false，仍发送 1 次，事后才
state_changed。484 的检查又在 await analyst(495) 之前；校验期间撤销时，实测返回
analyst_valid、非空 output、error=null。发送与结果消费必须各有最终的同快照校验。

### E3 / P1：deadline 仍依赖被取消方配合（原 F3）

src/bridge.ts:75 等待 fixture，348 直接等待 execute；只发 AbortSignal，没有独立收尾期限。
一个忽略 signal 且永不返回的纯内存 fixture，在 timeout_ms=20 后等待 150ms 仍无回执，
模拟发送 1 次。原用例让 fixture 主动响应 abort，未证明监督方能够自行终止等待。
validator 阶段的 external abort 还被 281/496 固定报为 timeout，实测应 cancelled 却得到 timeout。

### E4 / P1：禁网仍靠不完整补丁，零连接数无观测依据（原 F4）

network-guard.mjs 的 established 从未更新。DNS 只覆盖部分接口，Python sitecustomize
未覆盖 DNS/UDP；其他可执行文件、exec/execSync、Worker 等后代路径未被统一限制。
child_process 默认导出补丁不等于 named import 已同步；A12 手工透传 NODE_OPTIONS，
不能证明后代自动继承强制限制。isolate.mjs:17 仍先导入 DSH，再于 19 安装 fetch fixture。

这些是静态缺口和无网络对照证据；未证明 Cursor 曾真实出网。Codex 额外的系统级禁网
保护了本轮执行，但不能代替修复 candidate 自己的启动边界。

### E5 / P2：完成证据与有限错误回执仍不准确（原 F6/A11）

- src/bridge.ts:463–466 超限中止时直接写 complete。独立超限反例 finish_reason=null，
  仍 complete/invalid；没有读完的证据，不能声称完整完成。
- 453 仅凭 EMPTY_RESPONSE 认定完整。DSH 的 HTTP 成功但无 body 路径也使用此码，
  与收到 [DONE] 的空结果不同；该分支是静态确认，本轮未执行无 body 反例。
- runModel(null) 实测抛 TypeError，而非有限 invalid_config 回执。

## 为什么升级审查

F1/F3/F4/F7 同类根因连续两轮未关闭，触发用户要求的停止无依据反复改动规则。
本轮已完成主审和三个独立只读复核，证据支持改变实现机制；不再下发“把全部项目再补一遍”。

Codex 作出原离线批准范围内的实现裁决，不修改产品、生产 API 或合同 DTO：

1. 禁网由实验启动器的系统级边界强制覆盖全部后代；语言补丁只提供诊断，不作安全证明。
   没有该边界时拒绝启动 DSH。不能用真实外网探测验证它。
2. 哈希复用现有 Python snapshot_hash；Node 不重写 Python 数字格式、不舍入、不造第二套规则。
3. 生命周期后续单独处理：监督方拥有绝对 deadline 和唯一收尾权；取消不依赖 fixture 配合。
   发送前与校验后分别核验授权；只按实际观察记录 complete/unknown，不从错误名推测完成。

下一可验收任务刻意缩小为前两项基础机制，详见
[离线基础修复任务](S6-dsh-model-offline-foundation-cursor-20261013.md)。
生命周期问题继续开放，基础任务通过不代表整个离线验收通过。Cursor 未被自动启动。

## 证据与状态

忽略目录 .local/dsh-model-review-r1-20261013/ 保留独立证据；不提交机器路径和生成产物。

| 文件 | SHA-256 |
| --- | --- |
| boundary.mjs | b6d4d1368b1a4e49a369a13208be516e3c684e7e2032a38aa79f5f24a2b55f9b |
| boundary-results.json | 8b018109cf2d175663f9d46a64d210fb92dd50f5fd3a65e8ae901709216713e5 |
| replay-exact.jsonl | 10245c125069d532d236ba63d8293fab8773d68d23f985800521c78673ef592e |
| closure.json | 76f2e1cad2199f4ee0cfe4212a54d1e0dddab57947a46dd3000dd9d14824e631 |

开发：R1 候选已提交；整个离线验收：FAIL；部署：未执行；真实链路/客户交付：未通过。
回滚不操作运行系统，保留候选及证据；后续仅显式范围补偿提交，不 reset/clean 或触碰 W04。
