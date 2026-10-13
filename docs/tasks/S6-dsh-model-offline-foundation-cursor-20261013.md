# Cursor 离线禁网与哈希基础修复

任务：S6-DSH-MODEL-OFFLINE-FOUNDATION-01。状态：READY TO FORWARD。
这是连续同类失败后的机制审查裁决，只修原离线合同的两项基础，不继续整轮生命周期补丁。

## 开始基准与范围

先读 AGENTS、baseline README/Execution/Architecture/Tech Stack/Dependency/V1 DoD、
[批准 CR](CR-S6-DSH-MODEL-001-offline.md)、[离线合同](../../contracts/dsh-model-execution.offline.v0.md)、
[R1 复审与裁决](S6-dsh-model-offline-r1-review-20261013.md)。
代码基准 33fead2c693e087ad9ea3d1ea846afa20cead3d2，分支 codex/deepseek-connection-20261012，
工作目录仍为开发隔离树 source。精确开始 HEAD 随转发给出；33fead2..该 HEAD 只能是本次
两份 Codex 文档。先回报开始 SHA、状态和唯一 writer，记录全部保护文件及哈希。

Cursor 唯一写入范围：services/dsh-gateway/model-validation/ 的禁网启动器、哈希辅助、
必要接线和对应测试；另可新增 docs/tasks/S6-dsh-model-offline-foundation-report-20261013.md。
保留原 R1 报告作为历史证据。Codex 继续负责共享契约、前端及审查，不抢写实现。

不改生产 API/前端/DB/迁移/权限/配额/运行目录/既有 Gateway/上游 DSH/manifest/lock；
不接触真实凭据、环境敏感值或真实请求响应。DSH pin、TypeScript 6.0.3、Rolldown 1.2.9 不升级。
不下载依赖、不部署、不重启、不发真实请求、不开放业务、不释放历史 unknown。
主仓库 66 个保护文件和 W04 31 个冻结候选不动、不暂存，不绕过权限拒绝。

## G1：系统级禁网启动边界

实验唯一支持的执行入口应先建立系统级禁止网络的进程边界，再加载任何 DSH/第三方代码，
并覆盖 Python、Node 和其他后代进程；语言级 monkey patch 只作辅助诊断。
当前 Mac 可验证的候选是系统 sandbox-exec deny-network profile，本次 Codex 已据此独立构建复跑。
使用前核对实际可用性；若被权限拒绝或无法建立边界，明确报失败并停止，不能改成无遮拦运行。
不把它推广为 Linux 方案；Linux 继续未验证。

记录实际 launcher、profile 内容/hash、子进程启动方式和退出码；测试 launcher 缺失、
拒绝或启动失败时不会导入 DSH、不会进入 stub。不得仅凭环境标记声称边界已建立。
导入前将 fetch 设置为拒绝或安装封闭 fixture，禁止真实 fetch 回退。
全后代的强制限制由 launcher 负责，不能要求每个 child 自行传 NODE_OPTIONS 才安全。
覆盖 named imports、Worker、Node/Python 后代以及替身的 DNS/UDP/HTTP/TCP 路径。
不得访问公网或真实服务做“阻断测试”；使用替身、可核验启动行为及本机系统边界证据。
区分阻断计数、模拟发送数与观测范围；删除或明确标注没有观测来源的 established 数字，
不能继续用恒为零的字段作验收证据。

## G2：Python 唯一 canonical 计算

停止维护 pythonNumber/toPrecision/手工指数规则。复用 apps/api 中现有 snapshot_hash，
只读导入、不修改其实现；JSON 序列化后由同一 Python 辅助统一计算 requestDigest、
snapshot_hash、output_hash。保持合同既有顶层字段剔除与 output 包裹规则。
Node 负责严格 JSON 校验、传递及核验有限返回值，不自行产生另一份 canonical 数字文本。
辅助调用有输入/输出上限、明确超时和退出清理；受 G1 限制，不访问真实配置或网络。
这只是离线内部辅助，不新增生产 RPC、路由、数据库协议或合同字段。

先保存修复前失败：两个不同数值 0.1234567890123456 和 0.1234567890123457 当前 hash 相等，
分别与 Python 不等；1e16 也不等。修复后两值必须不同且各自与 Python 相同。
覆盖嵌套 input、完整 request/output、正负指数、Unicode 键、负零以及非 JSON 值拒绝。
非 JSON 数值、对象、循环引用或缺失必填输入应在发送前产生有限错误，不允许静默折成 null。
用同一 execution_id 加上述不同 context，证明返回 idempotency_conflict 且新增发送 0；
不只比较两个 helper 的 hash。

## 停止点与交付

本任务只关闭 E1/E4 基础机制及相应有限输入错误；E2/E3/E5 的授权、deadline、完成语义
保持开放，不同时重写执行状态机。确有接线依赖时只做最小调用调整，新增设计差额交 Codex。
保持已有 DSH 真执行、标准装饰器、逐执行状态和发送事实修复；不得删除或弱化既有断言。

提交 G1/G2 逐项期望/实际、命令/退出码、构建 hash、依赖来源和已知未关闭项；
如运行 D01–D12/A01–A12，必须通过 G1，结果不能覆盖独立反例。单独报告基础任务状态和
整体离线验收状态；两项基础通过也不能把整个离线合同标成 PASS。
不声称已部署、真实链路通过或客户可交付。

只显式暂存白名单路径，审完整 staged diff 后本地 checkpoint，重核保护哈希和遗留进程。
不得 amend/reset/clean/add -A/push/PR。仅停止本任务自己的进程；回滚不接入候选，保留证据。
完成基础回报即停止，等 Codex 复审后再处理生命周期，不自动开启下一阶段。
