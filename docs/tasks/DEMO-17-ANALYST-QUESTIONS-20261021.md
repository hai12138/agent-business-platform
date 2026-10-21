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
| DEMO-17B3 | 新 provider questions PostgreSQL 完整链测试 | 完成/历史/Outbox/回执/Draft 不变；约 180–260 行 |
| DEMO-17B4 | PostgreSQL 守卫与篡改负例测试 | 现有 SQL 守卫、原子性、问题与哈希匹配；约 160–250 行 |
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
