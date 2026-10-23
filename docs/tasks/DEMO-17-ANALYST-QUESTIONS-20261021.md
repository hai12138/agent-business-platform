# DEMO-17 — 结构化反问执行记录

TASK: DEMO-17；STATUS: PASS_WITH_LIMITATIONS（P 已合入，后续实现与证据按下表推进）。
Human 2026-10-21 明确批准方案 A，精确边界见 [CR](CR-DEMO-17-ANALYST-QUESTIONS-001.md)
及 [合同](../../contracts/business-analyst-questions.v1.md)。P 卡基点 `release/v1` @ `dfc7fb9`，
任务分支 `codex/demo-question-contract-20261021`。不重复 DEMO-15R/16 已完成工作。

## 来源、保护与本卡范围

已读 AGENTS、canonical README、CONTEXT、PROJECT_STATUS、AUTOPILOT、交接 §4、DEV-PITFALLS，
Product/Domain/Architecture/UI/Frozen UI/Execution/V1 DoD、ADR 0002、Analyst/DSH 合同及 B02 映射。
遵守 P0 > P1 > P2 > P3 > P4 > P5。根 checkout 原未提交路径、其他 worktree、依赖链接、
原 gate/demo、部署配置与历史证据受保护；本卡先冻结八条文档路径，不在旧根分支开发。

P 只新增批准 CR、问题合同及本记录，为两个 owning Analyst 合同加指针，登记两份 UI 基线例外和队列。
无产品实现、数据库、依赖、权限、真实模型调用或服务变更；文档批准不作为功能/视觉/集成证据。
本卡检查、提交和原 gate 结果进入私有交接；NEEDS_DECISION 仍停止，不能自己 --confirm。

## 按依赖执行的小卡

下列是预算和路径规划，不代替各卡开始前的精确 allowed。每卡最多约 8 文件/300 行，含测试与记录；
预算是初估，若复核超限，先新增拆卡记录再实施，禁止扩大已冻结清单。全部卡依序等待前卡合入。
路径缩写：API 为 `apps/api/agent_platform_api/analyst/`，API tests 为 `apps/api/tests/`，
Web data/features 为 `apps/web/src/data/`、`apps/web/src/features/`。

| 卡 | 单一范围与预计主路径 | 验证与预计增量 |
| --- | --- | --- |
| DEMO-17P | 批准 CR、合同、两份 UI 基线及队列 | 八份文档、baseline、原 gate；约 240–280 行 |
| DEMO-17A1 | API 新 question_sets.py 及 test_analyst_question_sets.py | 边界/唯一性/题目映射；仅定义结构，约 180–260 行 |
| DEMO-17A2 | API domain.py 的 ProviderAnalystResult 双读及新兼容测试 | 缺省不序列化、旧 canonical/hash、新证据绑定；约 180–260 行 |
| DEMO-17A3 | domain.py 的指引版本双读、生成边界测试 | 可读 /3 但当前仍写 /2，旧输出 schema 不扩展；约 180–260 行 |
| DEMO-17F1 | Web analyst-contract/api、新 question-set decoder 及测试 | 闭集/证据/有限 Unicode 对齐，旧数据不变；约 260–300 行 |
| DEMO-17AR | 私有精确兼容制品准备与验证 | API/worker/validator/Web 双读、旧生成；作为首次新写入前的回退下限 |
| DEMO-17B1 | API provider outcome、provider_worker 及 provider_execution/service、测试 | 新输出显式接入、原 receipt/文本投影，legacy 不变；约 180–280 行 |
| DEMO-17B2 | guidance.py、DSH validate_analyst.py 及相关测试 | /3 与 provider schema、固定 DSH 合成单次调用，无工具；约 180–280 行 |
| DEMO-17Q | 一次性 PG 验证支持的实施前预算细分 | 两份任务文档；不更改批准范围或验收 |
| DEMO-17B0 | tools/analyst_owned_postgres.py、tools/test_analyst_owned_postgres.py 与本记录 | 固定镜像、新建自有容器、随机本地端口与匿名卷；约 260–300 行 |
| DEMO-17B3 | 新 provider questions PostgreSQL 完整链测试 | 完成/历史/Outbox/回执/Draft 不变；约 180–260 行 |
| DEMO-17B4 | PostgreSQL 守卫与篡改负例测试 | 现有 SQL 守卫、原子性、问题与哈希匹配；约 160–250 行 |
| DEMO-17B5M1 | 上述 owned Postgres helper、单测及本记录 | 私有所有权元数据与精确重启；约 210–270 行 |
| DEMO-17B5M2 | tools/analyst_core_supervisor.py、tools/analyst_core_offline.py、tools/test_analyst_owned_core.py 与本记录 | 显式自有目标的隔离运行接线；约 240–290 行 |
| DEMO-17B5F | supervisor 单端口 sandbox 语法及精确期望 | 保留 localhost，仅替换已核验端口；插入 B5 验证前，约 12–25 行 |
| DEMO-17B5 | analyst_core_offline.py 与 core PostgreSQL 重启测试 | 固定 DSH+合成传输+新进程/数据库重启逐轮读回；约 160–260 行 |
| DEMO-17C1 | Web 新 analyst-question-answers.ts 及测试 | 源 Turn/题号/实际回答、8000 码点、旧题手填；约 220–270 行 |
| DEMO-17C2 | Web 新 useAnalystQuestions.ts 及测试 | 父层内存、题目/汇总、接收事实与完成分离；约 240–300 行 |
| DEMO-17C3 | Web 新 AnalystQuestionCard.tsx、测试及局部样式 | 选择/其他/切题/汇总/焦点，按钮不隐式发送；约 250–300 行 |
| DEMO-17C4 | BusinessWorkspace.tsx 与 BusinessInterview 测试 | 原 ui.run/sendBlocked 接线、普通输入不被清除；约 200–270 行 |
| DEMO-17D1 | BusinessInterview.renewal 与 question/interview hook 测试 | accepted 后读失败、未知、续期/失效/晚回调/换号；约 230–300 行 |
| DEMO-17D2 | 隔离题组夹具与专用 browser 工具启动/基础流程 | 真正 decoder/组件、合成证据、切题零请求；约 240–300 行 |
| DEMO-17D3 | 专用 browser 工具交互/截图及整体验证记录 | 1448×1086/窄屏、键盘/长内容/单次提交；约 200–280 行 |
| DEMO-17R | 原批准范围的最小本地部署与来源/回退核验 | 依赖全部证据及原闸门；无新增真实模型调用预算 |

## 必须保留的实施门

不能直接把旧 AnalystResponse/AnalystOutcome 的共享类型全局扩宽：DSH validator 自动由类型生成
模型 schema，provider service/worker 由 outcome 类型接纳写入；双读阶段须继续拒绝新生成。
在实际环境首次保存 /3 context 或 question_set 前，AR 的兼容回退制品必须准备并验证完毕。
无需为了本登记卡重启服务。最终 R 的新写入只在 B3–B5 的真实一次性 PG 证据齐全后启用；
gate 跳过 integration 或无测试库都不算通过，不擅改迁移或 SQL 守卫。

Web 的 UTF-16 string.length 与后端码点计数有差异；F1/C1 仅对本功能涉及的 Analyst
问题/答案路径对齐并测试，不借机重写全局文本规则。12×1000 字题干配短答案必须可发送。
推荐 ID 用于选择，发送实际 label；自定义保持独立类型，防止与 provider ID 混淆。
确认接收使旧题不可再发送；后续读取失败可保留答案供查看，不能把“仍有草稿”当作重试许可。
原消息输入、真实身份隔离、未知锁、单次 invoke 和 Proposal 确认均不弱化。

## 验证与下一步

各实施卡运行相关单元/合同/集成检查和原 gate；最终完整 Web lint/typecheck/test/build、
后端/DSH/PG 与浏览器证据不得因拆卡省略。严格区分实现、自动化、Human 视觉和真实模型表现。
原有存量失败按精确 ID 比较，保留测试和断言；受保护文件及原脚本摘要核对保持。
P 已由 Human 合入 `14b6c37`；题卡功能尚未实现或部署。

## 2026-10-21 连续执行授权

Human 明确要求“继续推进到完成实现”，并将 check 命令、结果审查和 merge 交由本会话执行。
本主题依序完成各卡，不再要求 Human 转述普通检查结果；仍使用原 gate，不修改脚本或基线。
PASS 可合入；NEEDS_DECISION 在已批准范围内由独立只读子审查核对具体差异及原报告，
结论允许合入后由本会话使用原 merge --confirm。本条只替代本主题原先必须新开 Human 审查会话的程序。
客观 FAIL 不合入；新增产品决定、迁移、依赖、权限、保护重叠或两次闸门失败仍停止。
不新增真实模型调用预算，不自动开始本主题以外任务；部署继续遵守兼容制品和 PG 证据前置门。

## DEMO-17A1

定义有界 QuestionOption/QuestionItem/QuestionSet 及题目投影一致性校验，附严格边界与负例测试。
只定义类型，不接入 provider reader、生成 schema、指引或 legacy 路径；后续卡继续负责这些边界。
目标检查、原 gate 和提交信息见本卡私有交接；本卡不宣称 UI、PG 或真实模型已通过。

## DEMO-17A2

Provider 结果新增新旧题组双读；旧输出字段及 canonical/hash 保持，新题组参与完整证据校验。
原 AnalystResponse/AnalystOutcome、模型解析器、worker 和 provider 输出入口仍保留旧生成边界。
以合成结果验证兼容和篡改拒绝；本卡不产生实际新模型输出或数据库写入。
A1 已合入 `e7d9144`，原 gate 2932 通过且存量失败/ruff/mypy 无新增。

## DEMO-17A3

指引读取接受 /1、/2、/3，缺省仍为 /1；当前生成常量仍为 /2，旧输出 schema 未扩展。
保留未知版本拒绝测试并将其输入升为 /4，增加历史上下文、关联和 canonical/hash 兼容验证。
A2 已合入 `cc40d2d`；原 gate 2949 通过，存量 63 个失败 ID、ruff 9、mypy 53 无新增。
本卡仅阅读兼容，尚未产生新指引或题组的实际写入。

## DEMO-17F1

Web Provider Questions 双读保留可选题组，逐层闭集验证、题干投影和内外 canonical 核对。
消息请求、保留消息和题干的相关长度统一按 Unicode 码点计算；其他字段的全局规则不扩展。
复用合成 Provider 夹具覆盖合法/非法结构、原文和证据边界，尚未接入题卡交互。
A3 已合入 `ff60ed9`；原 gate 2962 通过，原有失败 ID、ruff、mypy 无新增。

## DEMO-17B1

AR 已完成同源 API/worker/validator/Web 兼容制品及独立复核，基点为 F1 合入 `9f8599c`。
新增平台 Provider response/parser，worker 与执行服务显式接受题组 outcome；旧 parser/types 保留。
合成文本经真实内存服务链验证题组/旧问题、完整回执和原题干文本，Draft 与历史不变、仅调用一次。
非法题组产生有计费证据的结构失败；绕过解析器的非法传输仍保持 unknown，不降级或自动重试。
166 个定向用例、四个 Python 路径 ruff/mypy 通过；完整原 gate 由父任务后续执行。
本卡未切换 DSH schema 或 /2 指引、未部署或调用真实模型；PG/重启证据仍待后续卡。

## DEMO-17B2

B1 已合入 `6efcbe1`，原 gate 2975 通过且存量失败一致；AR 兼容回退制品已准备。
选择 /3 通用题组指引和平台 Provider schema/parser，旧类型/解析器及历史读回仍保持。
保留旧测试函数名、旧 questions/interview 参数与对应断言，补推荐、自由输入和结构失败。
新增三项因依赖固定 DSH 隔离驱动归类 integration，旧两项 ID/分类保持；共用完整断言，不以普通 gate 排除结果作证。
176 个定向用例、六个 Python 路径 ruff/mypy 通过；原隔离驱动实际执行固定 DSH 的五种合成用例均通过。
同时验证两条指引进入 wire、schema 闭集和可选界限、单次调用/回执、原文投影及 Draft 不变。
原 OS deny-network、固定 bundle 哈希和数据库入口阻断保持；精确命令、日志与 JUnit 在私有交接。
未部署、未调用真实模型或数据库；完整原 gate、PG/守卫/重启证据继续由后续步骤完成。

## DEMO-17Q — 一次性 PostgreSQL 证据支持细分

B2 已合入 `46298bf`；原 gate 2985 通过，原有 63 个失败 ID、ruff 9、mypy 53 无新增。
只读核对发现原测试端口已由旧容器占用，不能复用或停止它。固定 ARM64 PostgreSQL 镜像已缓存，
沿用 `infra/images.arm64-dev.lock.json` 精确 pin，不拉取、升级或新增依赖。
依序执行 B0 → B3 → B4 → B5M1 → B5M2 → B5；每卡仍先冻结精确 allowed，再实施、原 gate 合入。

B0 仅提供新 UUID 名称和所有权 nonce 的一次性测试容器；Docker 分配唯一 loopback 随机端口，
拒绝既有测试/开发/运行端口。使用新匿名数据卷保持重启数据，禁止复用现有卷或容器。
固定镜像、平台、测试用户和数据库；封闭环境不承接真实数据库、模型或凭据配置。
连接及清理前核对精确容器 ID、名称、标签、镜像、端口与卷；未知创建结果不得猜测清理。
仅停止已证明属于本次的精确 ID，由容器原生清理回收其匿名卷；不扫描删除其他资源。

B3/B4 的新测试模块使用该目标并复用原迁移 runner，实际运行事务与守卫负例，跳过不计通过。
B5M1 将精确所有权投影保存为 owner-private 有界元数据；读回仍须 Docker 实况核对，
重启只操作本次 ID，核对同一端口/卷及数据库启动时间变化。元数据不是独立所有权证明。
B5M2 新增显式 owned-target 分支，原固定端口 DSN 校验路径保持；只向 OS 隔离进程放行
验证后的单个本地端口，不接受任意 DSN/目标，不改变 DSH deny-network 或三次调用槽。
B5 由外层自有容器控制器完成真实重启，内层保留原固定 DSH 和合成传输；新进程逐轮读回
问题、选项、指引、canonical/hash、回执和历史，验证调用数不增加，之后清理本次测试容器。

本拆分只增加测试证据支持，不授权 SQL、迁移、旧 DSN 守卫或产品运行路径修改。
C1 及之后功能顺序、全部原验收和 R 部署前置门不变。

## DEMO-17B0

Q 已合入 `67a4961`；新增一次性 PostgreSQL helper，固定本机 Unix Docker endpoint 和批准镜像。
只创建新名称/nonce、随机 loopback 端口与匿名卷；连接和清理前核对精确身份、镜像、端口和卷。
未知创建/归属结果不扫描或猜测清理，已验证容器只按精确 ID 停止；不执行迁移或改旧 DSN 守卫。
34 个完全模拟的单元测试、两路径 ruff/mypy 通过，覆盖误配、篡改、超时及失败清理。
本卡没有启动容器、连接数据库或重启服务；实际 PostgreSQL、重启证据及原 gate 仍待后续执行。

## DEMO-17B3

B0 已合入 `767bf1a`；新模块仅接自有一次性 PostgreSQL，复用原 migration runner 与 Provider fixture。
本地覆盖 database/lifecycle fixture，避免原 lifecycle 清理的全局 DSN；旧目标、SQL 和守卫均不变。
真实 worker 对旧问题、自由输入和推荐题组三种合成输出完成提交，均通过完整 canonical/hash/回执校验。
验证三轮 revision、两类 Outbox、原文 assistant、无 Draft/Business 历史或 Proposal 变化及单次调用。
新 repository/application 实例读回一致，已有 Provider 历史继续阻止 operational down。
三个实际 PG 场景零跳过通过；目标 ruff/mypy 通过，JUnit 保留本次容器/端口/匿名卷身份供私有审查。
本卡无真实模型调用或服务部署；数据库守卫负例、实际进程/数据库重启与原 gate 留给后续步骤。

## DEMO-17B4

B3 已合入 `b59908d`；复用自有 PG fixture 和真实 worker，仅回滚最后完成事务以保留实际 claim/receipt。
选项 label/description 或移除题组即使重算完整 canonical/hash，原回执仍拒绝替换；另验外 canonical、hash 和问题投影。
缺 revision、Outbox、assistant 或错误助手文本分别命中原 FK/事务守卫，完整前后状态一致、计费保留。
同一路径完整 SQL 提交正例通过，原两条修订不变、仅追加第三条；无新增调用或 Business 事实变化。
11 个实际一次性 PG 场景零跳过通过，目标 ruff/mypy、baseline 和保护检查通过；精确证据在私有交接。
未改 SQL、迁移、旧 fixture 或守卫；实际进程/数据库重启、原 gate 和部署仍留后续步骤。

## DEMO-17B5M1

B4 已合入 `a899435`；自有 PG helper 新增七字段私有元数据，不保存 DSN 或密码。
只创建新文件，检查目录/文件权限、属主、单硬链接、逐层无符号链接及有界闭集内容。
纯读取仅验证元数据；公开加载必须再核对 Docker 实况，元数据不能独立授权操作。
重启前后核验同一 ID、端口和匿名卷；默认空库检查保留，仅重启读回允许既有平台 schema。
72 个新旧模拟测试及目标 ruff/strict mypy 通过，覆盖误配、权限、篡改和未知重启结果。
本卡没有实际 Docker、数据库或服务操作；实际重启、启动时间变化与完整 DSH 读回仍待 B5。

## DEMO-17B5M2

M1 已合入 `36b286d`；离线 supervisor 新增显式自有目标，外层核验后生成私有证明与单端口隔离配置。
原固定测试 DSN/profile 保持；自有入口拒绝外来 profile/DSN，内层只读取证明并核对固定派生连接。
主 driver 与 fresh readback 共用纯读取，拒绝 PG 环境覆盖，额外验证三个旧数据库端口不可达。
证明由子进程环境继承，不进入 DSH 环境；原四字段 session、网络禁用与三个调用槽均保持。
90 个新旧模拟测试及三路径 ruff/strict mypy 通过，原断言保留；私有交接记录基线和保护检查。
本卡未运行 Docker、数据库或 DSH；B5 将接入 core 测试并完成真实重启与逐轮完整读回证据。

## DEMO-17B5F

M2 已合入 `f30f366`；B5 实际启动发现 macOS sandbox 不接受数字主机加端口的 remote ip 表达。
仅保留原 profile 支持的 localhost 主机并替换已核验随机端口；实际 DSN 的固定 host/hostaddr 不变。
旧入口、DSH 网络禁用、三个调用槽及外部/三个旧数据库端口拒绝保持；不访问任何数据库。
精确 mock 期望先复现失败，再验证 90 个模拟用例、目标静态检查及实际 sandbox 解析与四项拒绝。
本修复插入 B5 验证之前，原 gate 与独立审查仍须通过；B5 完整合成链和重启读回尚未完成。


## K00-B5-FIX — 2026-10-23 批准的最小一致性修复

Human 明确批准 B5 停止报告中的修复，要求验证后继续 K00、不开始 K01。
真实一次性 PG 暴露既有问题：Analyst 规范化补齐 role_need 后，Proposal 保存了改写后的
Interview，与 0063 守卫要求的原 provider response 不一致，第二轮完成被拒绝。
本卡仅让规范化值用于 proposed Blueprint 计算，Proposal.interview 保留原始输入；
原回执/canonical、SQL/迁移/守卫、字段、权限、人工确认与直接提案路径不变。
回归先复现规范化分支失败，再验证原文完整保留、待确认草稿不变、确认使用计算后的蓝图，
以及未启用规范化的直接提案。原 B5 和 K00-B5 未提交文件保留在各自工作区。
原 gate 与 B5 真实固定 DSH/PG 重启证据分别记录，不把普通测试通过当作启用验证完成。


## K00-B5-PORT — 保持原重启端口门的测试支持

K00-B5-FIX 已合入后，真实核心链通过提案保存/确认，继续触发 Docker 随机空 HostPort
在重启时重新分配的问题；原同端口校验正确拒绝继续，失败证据保留。
为完成 Human 已授权的 K00，在 B5 前插入独立小卡：由本机 loopback port0 选择一次随机端口，
再显式固定给 Docker，核对创建后与重启后均不漂移。释放与 Docker 绑定间若碰撞，失败且不重试。
仍排除既有三个数据库端口，沿用精确 ID/名称/标签/镜像/匿名卷与私有元数据校验；
不复用旧容器，不改产品、SQL、迁移、网络隔离或真实调用规则。


## K00-B5 — 固定 DSH 与真实 PG 重启读回

在独立工作区复用原未提交 B5 两文件改动，原文件保持不动；保留后合入的 65536 上限与 B5F。
补齐原文保留修复和固定端口支持后，完整链 actual attempt-6 零跳过通过：三个固定 DSH
进程自然退出，合成 socket 共三次请求；题组、选项、/3 指引、canonical/hash、回执、计量、
历史/Outbox、提案和确认后的 Draft 在真实数据库重启及新进程 HTTP 读回后完整一致。
实际 host adapter 的回执枚举仍为 real_provider，但全部 socket 是合成替身且 OS 禁止外连，
不作为真实模型集成证据。原一次性库和匿名卷准确清理，无现有服务或业务库操作。
旧夹具需求数量改为精确核对两条：原显式角色需求与已批准规范化派生的申请人节点需求；
均已确认，bindings 仍空。保留旧断言覆盖，不通过跳过规范化、第二轮或数据库守卫获得通过。
之前的提案冲突、过时数量/证据枚举及随机端口漂移失败全部保留。90项原模拟检查、目标ruff、
配置mypy对照无新增错误；原闸门另行记录。下一步 C1，不代表题卡UI或真实模型启用验收完成。

## K00-C1 — 答案投影与消息

B5 已原 gate PASS 合入 `cd55aed`，真实重启后完整读回通过；原 SQL 守卫不变。
新增纯函数从已解码结果投影题组，旧问题仅提供自由输入；推荐 ID 与自定义答案区分。
单条消息只带来源 Turn/修订、原题号和实际回答，不重复题干或描述，统一按 Unicode 码点限制 8000 字。
覆盖遗漏/空白/非法选项、原文不变、12×1000 字题干配短答案和边界，不增加请求或改变原发送流程。
卡片交互接线、浏览器和部署仍由后续卡完成；本卡不宣称真实模型或 Human 视觉验收。

## K00-C2 — 父层答案生命周期

C1 已原 gate PASS 合入 `45f4c23`。新增父层 hook，答案按身份/会话/source Turn 与修订保存于内存。
只读重建、同身份续期、加载中的暂时隐藏不清空；身份/会话变化清空并隔离 ABA 晚回调。
观察到新的已接收 Turn 即退休旧题，与后续读取/模型是否成功分离；旧历史不复开，原未知发送锁继续由 interview hook 持有。
覆盖切题/汇总保留、未知与确认接收、下一题组、修订/身份/会话边界；未添加网络或浏览器存储。

## K00-C3 — 单题卡呈现

C2 已原 gate PASS 合入 `b81883f`。新增受父层控制的题卡：单题进度、无预选推荐/其他、自由输入、上下题及完整原文汇总。
所有卡片按钮显式非 submit，文本 Enter 保留换行；切题聚焦题干，局部样式处理长内容，退休答案仍可查看。
SSR 验证推荐/旧题、汇总、禁用与防隐式发送；真实交互/窄屏/键盘在 D2/D3 验证，C4 接线前不会出现在业务页面。

## K00-C4 — 接入原发送流程

C3 已原 gate PASS 合入 `eeac82a`。题卡位于原业务分析对话列，父层在加载隐藏期间仍保留答案。
仅显式提交全部回答才调用原 ui.run → interview.send，共用发送/未知锁及模型状态门，未新增 invoke 或确认提案入口。
卡片提交不拼接或清空普通输入；自由消息确认接收也退休旧题。覆盖双击/两入口并发、原锁、未答及隐藏保留。
后续 D1 竞态、D2/D3 浏览器、R 精确兼容回退与启用验证仍须完成，未部署或调用真实模型。

## K00-D1 — 异常与身份竞态

C4 已原 gate PASS 合入 `4c231e5`。增加原 interview hook 与父层卡片联合验证：已接收但历史读取失败仍退休，未知发送继续锁定，精确幂等读回后退休，单条回答只 invoke 一次。
父页面覆盖正常续期、失效恢复、晚成功/晚发送、换身份/会话及普通输入保留；未修改发送/权限实现或放宽原断言。
测试无真实网络、账号或供应商；浏览器真实 DOM、键盘与长内容验收在后续 D2/D3 完成。

## K00-D2 — 生产 App 隔离浏览器基础链

D1 已原 gate PASS 合入 `b504c54`。原合成身份/API夹具增加显式 scenario 接缝，仍在身份、所有者和 JSON 校验后；默认行为和外连阻断保持。
新夹具只返回带完整 canonical 的合成题组/回执；生产 App 正常登录，经真实 decoder、题卡、原发送与 invoke 路径计数验证。
基础浏览器检查覆盖无预选、切题零写请求、单条答案/单次 invoke、普通输入保留及接收后不可重复提交；无真实模型或业务库请求。

## K00-D3 — 浏览器与完整 Web 验证

D2 已原 gate PASS 合入 `e4451aa`。真实生产 App 在固定 1448×1086 / 390×844 视口通过键盘单选/其他、Enter 换行、切题焦点、返回改答、双击单次提交和同身份续期保留。
12×1000 字题干、160 字推荐和500字说明通过窄屏折行/滚动，汇总保留完整题干，最终答案消息149码点；旧题手填、Unicode空白/超长阻止且不截断通过。
所有场景均是封闭合成 transport，零真实供应商调用。截图检查确认可操作，前期动态缩放/长页捕获残影原样保留；最终固定初始视口证据正常，未为截图改动产品布局。
完整 Web eslint/tsc、203文件3418测试和生产构建通过，保留已有大 chunk 警告；原闸门另记。
Human 视觉和有明确预算的真实模型表现仍独立，不据合成结果声称通过；下一步仅 K00 最小兼容制品与启用核验，不开始 K01。

## K00-R — 匹配制品、兼容回退与本地启用

STATUS: PASS_WITH_LIMITATIONS。Human 批准继续 K00 后，按原最小本地部署授权执行；不开始 K01。
API/Web 均启用 `806174c` 固定源码，DSH bundle 沿用19D已验证的 `ca168984…`，
实际 runner/validator 指向同一 API archive。六个模块来源、实际schema/parser、旧/新题组及指引/1/2/3读取通过。
独立兼容回退 `7faefac` 只恢复旧 /2 生成指引与旧 validator；保留新题组读取、65536及截断修复，
不合入发布线。两个实际运行包各37项上限/历史/截断测试通过，两个真实配置预检通过后才切服务。
回退只能使用已验证的显式兼容 pair 与兼容 Web；禁止旧 original/default api-rollback 回退至不兼容包。
本次准备并预检回退制品，未声称做过运行中故障恢复演练。

启用前六类待工作/在途计数均零；原4条generating历史保持不变，不作为清理对象。
原操作锁下调用原API/Web切换；实际启动来源、资格、profile与两服务健康通过，题卡相关Web模块可读取。
61张相关表计数/hash前后一致；零启动供应商调用，未发起真实请求。原gate/demo及根目录、原B5、依赖链接保护通过。
私有K00-R证据保留source manifests、兼容恢复capsule、预检、启动来源、数据库摘要、完整原失败与最终结果。
完整Web3418测试、B5真实重启、D2/D3生产App隔离浏览器作为功能证据；不把合成模型当真实表现。
Human视觉与有预算真实供应商调用仍待单独验收，最终V1和全量装配未完成。结项后停止。
