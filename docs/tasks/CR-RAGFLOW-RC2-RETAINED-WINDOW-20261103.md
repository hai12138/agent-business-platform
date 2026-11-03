# CR — 保留已完成处理的 rc2 运行资格延续

STATUS: PASS_WITH_LIMITATIONS 2026-11-03。Human 已批准 A–D；实现、当前服务安装、原请求恢复、真实检索、Human 覆盖确认、知识 r3 发布和同一 Agent r5 后继复验已完成。精确证据见 [执行记录](WORKORDER-EXTENDED-QUALIFICATION-20261031.md)。本 CR 的有限 TEST 接受不关闭原 GATE-DEP-01、历史 S FAIL 或暂停套件；不扩大费用、不重放旧工单。

## 已确认的问题与规则冲突

- K@3 generation `1417d686-acf8-4d4c-b0bf-de341a742bf7` 已完成两次真实文档向量化，账本为 32 tokens、CNY 0.02；只剩一次 query、最多 CNY 0.01。
- 同一引擎 incarnation、binding 和七类资格于 2026-11-02 19:16:53 UTC 到期。当前代码没有保留工作负载的续期入口。
- `contracts/content-provider-workload.v2.md` 的 Current facts 与 Successful document verification 两节仍要求这些独立资格有效。`g_repository.authenticate`、`g_issuer._current/_review` 和 SQL `g_guard_fact/g_guard_link` 均执行该约束。
- 原 incarnation/token/engine identity 和 binding/wire model 有唯一性约束，事实不可变。因此不能改旧时间戳，也不能凭新 UUID 把同一引擎冒充成新实例；重新解析会重复已完成的付费步骤。
- 当前浏览器对原结果提交一次 VerifyProcess，返回 409；查询同一键返回 404。`live_v2_service.accept` 在保存命令前签发资格，所以本次未产生新 command、claim、engine operation 或 provider call。页面正确保留未知锁，但现有 UI 没有沿该只读请求原键恢复的入口。

`docs/baseline/EXECUTION_PROTOCOL.md` 明确把过期手工窗口续期排除在日常本地部署授权之外，并要求冻结契约 / schema / CTA 的改变先有 CR。本提案解决这些具体缺口，不重开此前安全问题处置。

## A — 有界、追加式的运行资格延续

新增平台内部 `WorkloadRevalidation` 事实及一张追加式 `g_revalidation` 表。通过现有受信操作者导入机制提交精确批准摘要；不新增普通用户管理权限或公开签发 API。

每份事实必须绑定原 incarnation、binding 的完整不可变引用、TEST、原操作者、精确知识 / generation / source / configuration，以及七份重新核验的资格引用。原身份、token、wire model、模型与凭据代次、dataset/document、来源文件全部保留。新资格仍区分实际测量与原 pre-dispatch 声明；不能把旧声明改名为测量通过。

延续窗口由操作者一次明确签发，最多 24 小时，且不能晚于任何新资格的期限；读取或请求不能自动续期。同一作用域同时只能有一份有效延续；撤销后不得自动补发。原记录、原过期事实、审计与费用均保留，不修改旧 payload、hash 或时间戳。

当前事实通过精确镜像 / 源码摘要、现有公开配置只读回读、TLS、当前模型与凭据 / 权限 / 出网、原始文件与已有调用账本重新核对。沿用已经批准的四项有限 TEST 安全接受，68 项发现仍 OPEN；不要求重新扫描 / 升级，也不宣称原 GATE 全通过。新的安全接受只覆盖本次明确窗口和原范围。

在 ceiling、Admission 与 LiveQualification 的内部证据中增加可选的精确延续引用，并让对应 Python / SQL 一致校验。没有该引用的原路径和过期拒绝含义保持不变。新窗口只证明当前可用性，不替代历史成功文档证据，也不赋予新模型预算。

## B — 保留总费用与同一处理路径

保留两次成功的 document dispatch / completion / usage，禁止重新解析、文档预算补充和消费清零。当前 generation 的总限额仍是三次请求、CNY 0.03。

执行阶段只允许原两次成功结果的公开只读回读、H 原文映射验证，以及最多一次尚未执行的 query、CNY 0.01。新 query ceiling 必须在锁内核对 generation 的完整历史消费与未知请求；已有 query 入场、dispatch 或未知结果均不得补发。延续凭据本身不产生模型请求。

通过后继续 K@3 的原文覆盖报告、人工确认和正式 TEST 发布，然后只更新同一 Agent 的明确知识引用，冻结并启用其后继版本。原 r26 业务、七个已发布能力和全部已完成工单保持，不重跑六个已通过的办理动作。

## C — 原只读核验请求恢复

在现有知识页待核实区域，为 **VerifyProcess** 增加明确的“继续原核验”操作。只允许提交浏览器已保留的完全相同请求体和幂等键；先读取原回执，已有记录只展示原记录。仅在明确 404 且当前来源 / generation / 操作者相同后，由用户动作继续该只读核验。并发重试依靠同一键和服务端事务串行化，最多创建一个核验命令。

不自动循环重试，不生成替代键，不清除未知锁；不为 process、retrieve、publish 或历史未知模型请求提供这个入口。当前这一请求在后端修复后由已授权的浏览器测试沿原键恢复。权限变化、请求体冲突、未知网络结果及原命令进行中均保持锁定。

## D — 当前服务实施、验证与恢复

批准范围包含上述源码 / 契约 / UI 修复、必要的 owning baseline 说明、一份未登记的增量 up/down SQL，以及当前 local_acceptance_manual 的备份、验证、安装和最小 API 重启；不另建隔离环境。

增量只新增上述一张表及相关索引 / 约束 / 触发器，并修改实现精确延续引用所必需的现有资格 / ceiling / admission / publication 守卫。安装前固定完整 SQL 与源码摘要，在当前库回滚事务内验证正反案例，生成当前备份并比较 219 张原表和非目标对象。失败不安装；不重跑正式迁移、不删除 / 重建任何现有 schema 或卷、不写 grant。

验证必须包括：无延续仍拒绝过期；错误身份 / 来源 / 模型 / 凭据 / 资格及撤销拒绝；新资格不可被当前请求隐式替换；完整累计预算与并发限制；已有文档成功不重复消费；SQL 绕过拒绝；VerifyProcess 同键恢复、并发、404、断网和换用户；当前浏览器沿原路径完成原文、检索、发布及同 Agent 后继问答。全量检查沿用已有结果，只对受影响路径重跑并报告未跑部分。

运行回退先停用新的延续入口并恢复原 API 组合，保留全部追加证据。down 只能在新增事实为空时执行；有历史则拒绝删除，不能以回退之名清除审计。始终使用 localhost，保留 credential server 的 BPP 转发，不传入额外 RAGFlow 环境变量。

## 决定与停止条件

推荐批准 A–D，一次覆盖保留数据的实现与当前服务复验；不要求再次审批已批准的常规重启和原三次 / 三分费用上限。

若实现需要额外表、额外业务权限、新模型调用额度、不同依赖或删除既有事实，则超出此提案，必须停止说明。未批准前保持当前服务正常、旧 Agent 可用和已付费结果完整，不能将此提案标成完成。
