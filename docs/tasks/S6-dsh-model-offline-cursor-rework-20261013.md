# Cursor DSH 模型离线返修指令

任务：S6-DSH-MODEL-OFFLINE-01-R1。状态：READY TO FORWARD；未假定 Cursor 已开始。
这是原已批准离线任务的验收返修，不批准生产集成或任何新增真实请求。

## 开始与所有权

先读 AGENTS、baseline README、Execution/Architecture/Tech Stack/Dependency/V1 DoD、
[原任务](S6-dsh-model-offline-cursor-20261013.md)、[批准 CR](CR-S6-DSH-MODEL-001-offline.md)、
[离线契约](../../contracts/dsh-model-execution.offline.v0.md)和[审查发现](S6-dsh-model-offline-review-20261013.md)。

工作目录仍为开发隔离树 source，分支 codex/deepseek-connection-20261012。
实现基准：a5029fd0c4e55bd9fbbdc3b1cb9b89f12a86b33e。
精确开始 HEAD 由转发消息提供；确认 a5029fd..该 HEAD 只增加这两份 Codex 文档。
先回报开始 SHA、状态和唯一 writer，再实施。不得把较新无关提交或脏文件混入任务。

Cursor 只修改 services/dsh-gateway/model-validation/ 下隔离代码/测试/构建辅助，
以及自己的 docs/tasks/S6-dsh-model-offline-cursor-report-20261013.md。
Codex 是契约、审查指令及前端唯一 writer。不得改共享契约来迁就实现；无法满足时给出具体差额。
主仓库 66 个保护文件、W04 的 31 个冻结候选保持原内容且不暂存，不绕过既有权限拒绝。

仍禁止改 API/前端/数据库/迁移/权限/配额/运行目录/既有 Gateway/上游 DSH/manifest/lock；
不读真实凭据、环境敏感值、真实请求响应；不部署、不重启、不打开业务、不自动重试真实调用。
不安装或下载新依赖。DSH 仍为 ddefc45fbc7f8e46dd73185e68295696d1297887；LiteLLM 不引入。

## 执行顺序与验收

1. **先过构建及隔离前提（F4/F5/F8）。** 在导入 DSH 前建立可信拒绝网络边界及内存 fixture，
   覆盖 DNS/UDP/HTTP/TCP 和后代进程。用离线替身/阻断测试验证，禁止真实外网探测；
   不再以从不更新的 connections=0 作为证据。环境保持清空、路径只通过参数传入。
   用已有可核验锁定工具保留 @Remote 的标准语义，不删除上游代码或元数据。
   精确解析锁定版本并核验实际源码内容，不按目录遇到的第一个包选择依赖。
   若本机锁定材料无法满足，报告确切包/版本/架构/完整性要求并停止相关执行；不伪装通过。

2. **先复现再修复身份和生命周期（F1/F2/F3）。** 将 Codex 的反例写成正式离线测试，
   保留修改前失败证据，再修改实现。请求进入后校验并深冻结；真正发送前检查当前授权、
   配置及取消状态；任何阶段的依赖不得改变已参与 digest 的快照。
   每个 execution 独立拥有发送计数、开关和取消范围，迟到旧操作不能借用新执行的门。
   总时限从入口覆盖所有等待、准备、校验及返回，Python 校验必须有有界且可终止的执行方式。

3. **补齐确定性回执和互操作（F6/F7/F8）。** 零发送超时为 not_sent；完整空输出为
   complete/invalid；响应/文本超限取消底层流并给出 invalid_content，不丢 usage。
   claim 已发送事实不能等到 finishOnce 成功后才记录；sink 失败重读仍显示累计发送 1，
   新增发送 0。按既有 Python canonical 规则验证 request/snapshot/output，拒绝非 JSON 值，
   不改输入范围。修复超时/错误路径时不得丢失观察到的发送和使用量证据。

4. **补全以下反例并重跑 D01–D12。** 每项给出期望/实际、原执行累计发送及本次新增发送，
   以真实 stub 入口计数，不能只检查配置。异步失败用真正迟到回调，不能仅测试 mock 自身。

| 返修用例 | 必须证明 |
| --- | --- |
| A01 | 凭据等待期间撤销 revision/generation/authority，发送 0 |
| A02 | resolver 试图改 model/owner/input，不能改变已确认快照或发送到错误目标 |
| A03 | 不同执行并发各累计 1；一个完成/取消不截断或解锁另一条 |
| A04 | 前一执行超时后的迟到 resolver/回调，不能趁下一执行在途发送或污染回执 |
| A05 | 初次/终态重读授权等待、准备、校验子进程均受入口总时限约束；无超时后成功 |
| A06 | 凭据等待超时累计发送 0、not_sent；已发送结果不确定仍为 unknown |
| A07 | 真正空内容 + [DONE]、缺 [DONE]、截断、工具调用分别准确分类，保留可观察 usage |
| A08 | 262144-byte 响应、65536-byte 文本上限的边界及超限；取消完成、无后台继续读 |
| A09 | sink 失败后重读累计发送 1、新增 0；真正迟到结果不能覆盖终态或换 owner/model |
| A10 | 数字（含 1e-7）、Unicode 键、嵌套数据的 request/snapshot/output hash 与 Python 一致；非法值拒绝 |
| A11 | 封闭 DTO 的额外字段、缺失、类型、整数/长度边界；失败零发送且回执有限可解释 |
| A12 | 导入前和子进程的禁网证据、完整依赖源码哈希、装饰器元数据语义及可复现 bundle |

总时限测试允许机器调度抖动，但绝不允许先超过 deadline 再发送或返回成功。
MALFORMED_RESPONSE 可继续按契约列明映射缺口，但断言应锁定实际分类，不能用四选一掩盖变化。
缺失/异常/矛盾 usage 的组合独立测试；如 DSH 规范化后不可观察，报告该边界，不伪造原始证据。

## 回报、提交及停止

沿用原任务的所有 Git 和回滚要求：只暂存自己白名单路径，审 staged 全量 diff，
做本地 checkpoint，不 amend/reset/clean/add -A/push/PR，不带 W04。重核主仓库与 W04 保护哈希。

报告开始/结束完整 SHA、精确文件及 diff、DSH/toolchain/依赖来源与新 bundle hash；
每个 F1–F8 的处置和 A01–A12、D01–D12 的命令/退出码/逐项证据。明确哪些只静态检查。
若有离线合同硬门失败，用 FAIL 并列明阻塞；不能以 PASS_WITH_LIMITATIONS 包装当前违例。
开发完成、离线测试、部署、真实链路、客户交付继续分别报告，后三项本轮不能声明完成。

同根因连续两次失败，整理最小复现和证据后升级 Codex，不无依据换工具或放宽隔离。
完成回报即停，等 Codex 复审；不进入前端、集成、迁移或发布。
回滚仅是不接入候选并停止本任务自己的进程，保留历史、数据和证据。
