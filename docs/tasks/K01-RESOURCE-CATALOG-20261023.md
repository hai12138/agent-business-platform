# K01 — 第一批真实建模资源目录

TASK: K01；STATUS: PASS_WITH_LIMITATIONS（本检查点仅批准记录与拆卡；实现、合入、启用另记）。
Human 已批准 [CR-BC-B04 第一批](CR-BC-B04-modeling-resource-catalog-20261015.md)：
Model + Egress 权威目录、最小页面显式绑定与验证；业务权限策略另做设计，不开始 K02。
基点 release/v1 `2c7f893`；K00 API/Web 最后启用来源为 `806174c`，不得退回其不兼容旧制品。

## 开工、复用与保护

按 AGENTS 与 canonical README，已核验 CONTEXT、PROJECT_STATUS、AUTOPILOT、remaining handoff、
DEV-PITFALLS、Product/Domain/Architecture/Access/UI/FrozenUI/Execution/V1DoD、ADR0004/5/6、
三份 owning 合同、B03/B13/B14 映射、B04 原审核与 K00 交接。P0>P1>P2>P3>P4>P5。
现有 ResourceResolver、绑定/就绪/冻结、版本/依赖/Outbox与治理授权服务复用，不修改模型提示绕过缺口。
根旧 checkout、原 B5 两文件、所有原 dirty/untracked、依赖链接、原 gate/demo/历史证据受保护；
新任务 worktree 从发布线建立，每卡冻结 allowed 后编辑，显式 stage、全文 diff 与本地小提交。
私有开工快照记录精确路径和摘要，不把本机路径/配置/秘密提交到仓库。

## 依赖顺序与小卡预算

下面是实施规划，不是一次性 allowed；每卡开始前复核实际路径并冻结精确清单。
每卡 ≤约8文件/300行，含测试和记录。若预算不足先单独细分记录，不边写边扩 allowed。
各卡原 gate PASS 合入后才开始依赖卡；敏感路径 NEEDS_DECISION 仍按 AUTOPILOT 停止，不能自行 --confirm。
DEMO-17 的独立子审查例外只属于原主题，不自动扩展到 K01。

| 卡 | 前置 | 单一范围/主要路径 | 验证/预计行数 |
| --- | --- | --- | --- |
| K01-P | Human批准 | CR、本记录、三合同、Architecture/UI/FrozenUI八文档 | baseline/原gate；约240–290 |
| K01-A0 | P | business 新请求限定资源上下文、application/service；analyst/application；对应测试 | 两入口可信业务与身份、无上下文关闭/并发隔离；180–280 |
| K01-A1 | A0 | model_governance 新 modeling_catalog 与单元测试 | current TEST/read/disabled/规范版本/无秘密；200–280 |
| K01-A2 | A1 | capability 新 egress_modeling_catalog 与测试 | 当前业务/platform、deny类型可引用、deployment/PROD/停用拒绝；200–280 |
| K01-A3 | A2 | main 组合、必要 wrapper 版本委派、组合测试 | 普通/能力开关两种组合、无新增运行组件；150–240 |
| K01-A4 | A3 | business/analyst HTTP与事务回归 | 搜索→显式绑定→readiness→freeze；越权/版本变化/失败原子性；200–280 |
| K01-B1 | A4 | Web business-api 和定向测试 | 最小投影、已确认需求、原绑定回执、无新端点；180–260 |
| K01-B2 | B1 | 新依赖绑定 hook/测试 | scope/revision/身份/续期/未知写入/晚回包；220–290 |
| K01-B3 | B2 | 新两类资源选择组件/测试/必要局部样式 | 搜索/无预选/确认取消/当前绑定/错误状态；220–290 |
| K01-B4 | B3 | BusinessDetailWorkspace 接线/页面回归与B03映射 | 仅依赖区域、原三栏/角色/冻结行为保留；160–250 |
| K01-C1 | A4,B4 | 新PG定向测试及原owned fixture薄接线 | 实际治理表/权限/绑定/冻结/事件/哈希；220–290 |
| K01-C2 | C1 | 进程与PG重启读回测试/驱动 | 新进程来源、精确版本/旧历史、零provider IO；180–260 |
| K01-D1 | B4 | 新封闭browser API场景及harness薄接线 | 真实App/decoder/原绑定路径，不注入组件状态；220–290 |
| K01-D2 | D1,C2 | 浏览器交互/截图工具与验收记录 | 窄屏/键盘/搜索确认/409/未知/续期/身份；200–280 |
| K01-Q | P | 独立业务权限策略设计稿，仅文档 | 版本身份/权限/迁移/实时grant区别/旧引用兼容，PROPOSED；150–230 |
| K01-R | A–D及Q记录 | 匹配制品/兼容回退、最小本地启用、任务队列/状态/结项 | 全套检查/在途与权限/源hash/健康/数据保留；每步骤≤300 |

A0 的业务身份必须由已经授权的入口产生；不修改原 EventContext 公共审计含义，也不把业务写进共享单例。
A1/A2 不要求 supplier 配置、Key、网络许可；只读治理库与现有中央 read 授权。
A3 不丢失 Channel/Plugin/Capability 精确版本委派，不改 Role/Service 版本语义或旁开授予权限。
A4 对直接字段 Egress 引用和 requirement binding 均验证，不仅测试搜索；已冻结内容不得受适配器启用影响。
B 系列只支持已确认 Model/Egress 需求；直接字段引用仍通过既有提案确认流程，不新增任意字段编辑器。
C 使用固定现有镜像和新建自有一次性 PG，核实容器/端口/匿名卷所有权，不复用运行库/旧夹具或已有受保护文件。
D 使用真实生产 App + 封闭合成身份/API，仅作为浏览器证据；不是 supplier 或 Human 验收。
R 必须保留 K00 question_set/指引历史与65536读写边界；无新增真实模型调用或凭据/权限/迁移操作。

## 验收矩阵与停止点

- Model：规范 current revision、TEST/停用/read过滤；禁止把历史修订、缺Key或legacy runtime_eligible 当成新的调用授权。
- Egress：环境/启停/业务归属/部署范围、版本；可绑定deny记录不改变真实出域判定，正文不泄露。
- 安全：默认 enforced 下允许/拒绝/显式资源/撤权、缺身份、Service主体、跨用户/业务；开发模式不新增旁路。
- 事务：搜索和取消无业务写；一次确认一条修订/事件；过期绑定/草稿返回冲突或缺依赖且不部分写；冻结hash/老历史保持。
- 浏览器：无默认选择，来源/修订展示，权限/空候选/过期区别，重复点击单写，未知锁、同身份续期、换号与晚响应隔离。
- 验证层次：unit/HTTP、真实一次性PG及重启、全Web lint/typecheck/vitest/build、原gate、浏览器及最小启用分别记录。
- 不允许以删需求、跳过测试、放宽SQL/权限或合成目录替代真实接入；旧基线失败须精确ID对照。
- 敏感文档、任何未批准产品选择/迁移/依赖/保护重叠/硬门失败按原协议停止；不可自动进入 K02。

## 独立业务权限策略设计方向（未批准实施）

Q只准备可审阅选项：首选Business-scoped稳定身份+不可变版本化定义，复用现有角色/动作/Data Scope；
定义不是实时grant，确认/冻结不授予执行，运行时仍取当前grant和业务约束交集，不建第二授权引擎。
需比较独立注册表与现有v4能力授权要求适用范围，明确谁能创建/修订、停用与旧实例规则、
迁移和引用完整性、历史版本与实时撤权、回退/归档；不能把旧policy引用改解释为Role或Model Policy。
精确合同/迁移/权限动作尚未批准，设计完成须另行决定；不使本批Model/Egress等待其实施。

## 本检查点证据

K01-P仅文档，尚无目录/UI实现或启用结论。检查、提交、原gate及保护摘要进入私有同名交接。
后续卡更新对应证据；未运行项明确标注，Human视觉与真实集成不由自动化代替。

## K01-A0 — 可信业务上下文

P由Human确认后合入281f099。ModelingApplication仅在当前Human业务授权通过后建立不可变请求局部上下文；
现有Analyst入口已通过相同perform，复用其owner检查，不重复传客户端业务声明。嵌套/create/异常finally清理，
目录读取还要求原EventContext当前Human匹配；无共享实例状态或跨请求授权缓存。定向测试覆盖两入口/拒绝/换身份/并发。
本卡尚未接入Model/Egress目录；精确命令与原gate结果见私有同名交接。

## K01-A1 — Model 只读适配器

模型候选从当前治理修订按名称读取（最多100条），逐项复用中央read授权；缺可信上下文不读库。
仅当前启用TEST修订可引用，历史/非规范版本拒绝；投影只含原RegistryResource字段，不带配置或凭据，
不宣称调用能力。其他资源继续委派，基础设施异常不伪装成空目录；尚未接入main。

## K01-A2 — Egress 只读适配器

复用当前策略表与中央read授权，在同一平台事务内读取；仅当前Human与可信业务身份匹配时可查询。
启用TEST的平台/本业务策略可引用，其他业务、部署及停用记录排除；deny记录可引用但不改变运行时出域判定。
仅展示固定名称与ID/当前修订，拒绝历史与非规范版本；无新权限、历史表或策略正文输出。

## K01-A3 — 应用组合

生产create_app在同一数据库/身份下接入两类目录，保留Plugin/Channel外层及可选Capability组合。
Enterprise目录对非本类精确版本继续委派，保留其他资源历史版本语义；构造不迁移、不授予权限、不启动provider。
无数据库或无身份图仍关闭；本卡构造与委派测试不替代后续HTTP/真实PG和页面闭环。

## K01-A4 — HTTP 与授权/事务回归

实际HTTP、中间件、中央Casbin授权、两类目录与业务/Analyst应用已验证搜索→确认需求→绑定→就绪→冻结。
测试覆盖显式资源allow/deny、撤权、过期草稿/资源版本、直接字段出域引用和会话owner/业务范围，失败不写绑定或修订；
冻结历史/hash不因撤权改变。本卡仓储与外部身份是明确合成边界，真实PG/重启证据仍由C卡补齐。

## K01-B1 — Web 目录投影与绑定回执

Model/Egress候选严格读取已批准的最小权威元数据，拒绝额外配置、重复身份和非规范修订。
新增客户端绑定入口复用原路由，只处理当前Draft已确认的两类需求，明确提交所选ID/版本及expected_revision；
核对回执业务、修订与精确绑定，不把不确定响应当作成功。其他资源类型保持原行为，页面接线随后完成。

## K01-B2 — 选择与写入状态

每项确认需求按当前会话/业务/需求/修订隔离搜索与晚回包，同身份凭据轮转保留选择。
同步防重复提交；成功后读取当前草稿及依赖/就绪状态再报成功。网络或回执不确定时锁住写入，
取消和修订变化不解除待核查状态；只读回精确绑定后解除，无自动重发。HTTP明确拒绝要求重新选择。
