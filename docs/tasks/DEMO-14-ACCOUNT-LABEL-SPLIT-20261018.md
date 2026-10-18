# DEMO-14 — 登录账号显示实施拆卡

Authority: [CR-DEMO-14-ACCOUNT-LABEL-001](CR-DEMO-14-ACCOUNT-LABEL-001.md) option A，Human 2026-10-18 已批准。
STATUS: PASS_WITH_LIMITATIONS（后端、前端与合成浏览器回归已合入；专用数据库集成、启用与真实验收尚未完成）。
Base: `release/v1` @ `7226a9c`；14P 分支 `codex/demo-account-label-contract-20261018`。
既有 DEMO-14 条目保留为最终验收，实施子卡插在其前；14P 合入不代表账号显示已修复。

## 共同边界

只给已需要的稳定 Human ID 增加可信登录 username 标签。Self 来自当前已认证启用 Human；
其它目标先逐项 exact `platform_user/read`，任一不允许则整批 403，不探测绑定或 IdP。
保留原 session/User/Profile DTO、资料独立授权、平台/业务权限、服务身份分离、原候选集合、
所有请求/路由/审计/历史 ID；无资料扫描、账号回填、迁移、依赖变更、通配授权或模型调用。
原认证事务持有安全锁；外部整批最多五秒、每批十个 ID、无自动重试，不为读取重构全局锁。
专用 reader 默认关闭。配置、凭据与真实账户证据只能在私有启用卡处理，不能提交仓库。

每卡先冻结 private plan/allowed，再从最新 release/v1 开任务分支。下表是候选精确路径，
开卡时核对实际依赖；预计超过约 8 文件或 300 行必须先拆卡，不压缩实现或减少测试凑预算。
各实现卡都更新本记录对应行的证据，计数已经包含此文件；不额外逐卡改队列或状态页。
前置卡必须已合入才开始依赖实现，未挂载的中间代码不等于上线。所有卡保留原 gate；
14P 修改敏感文档，预计 NEEDS_DECISION，须停止交独立审查，不能自行 --confirm 或提前做后续卡。

## 后端卡（顺序依赖）

下表 `api/` 表示 `apps/api/agent_platform_api/`，`tests/` 表示 `apps/api/tests/`。

| 卡 | 允许范围候选（另加本记录） | 验收 |
| --- | --- | --- |
| DEMO-14P | account-labels 合同、批准 CR、Access Control/README/UI 基线、本拆卡记录、AUTOPILOT、PROJECT_STATUS，共 8 路径 | 仅文档；审批准确、链接/基线/原 gate，保留独立审查门 |
| DEMO-14A | 新 `api/account_labels/__init__.py`、`domain.py`、`service.py`；新 `tests/test_account_label_service.py` | 闭集纯投影与可替换端口；Human/self/逐项授权、先整批检查、拒绝零外部调用 |
| DEMO-14Q | 本拆卡记录与 AUTOPILOT，共 2 路径 | 仅预算规划；C/D/F1 在实现前细分，保留全部检查与权限边界 |
| DEMO-14B | 新 `api/persistence/account_label_repository.py`；新 `tests/test_account_label_repository.py`、`test_account_label_postgres.py` | 参数化只读平台 SQL；唯一受信绑定、停用/解绑/跨类型/歧义失败，原身份事实不变 |
| DEMO-14Q2 | 本拆卡记录与 AUTOPILOT，共 2 路径 | 剩余预算细分；E/F2 在实现前分卡，保留完整测试与权限边界 |
| DEMO-14C1 | 新 `api/account_labels/connection.py`；新 `tests/test_account_label_connection.py` | 固定可信目的地、有界 DNS、数值地址连接及正常 TLS；复用既有 NetworkDeadline，连接/握手/响应头共享绝对期限 |
| DEMO-14C1R | 现有 `api/account_labels/connection.py`、`tests/test_account_label_connection.py`；本记录和 AUTOPILOT | TLS 上下文在外部批次前准备；过期连接零 DNS，阻塞握手按共享期限退出 |
| DEMO-14C2 | 新 `api/account_labels/transport.py`；新 `tests/test_account_label_transport.py` | 使用 C1；固定目的地相对路径、禁重定向/代理/重试；JSON/编码/大小/慢正文/重复键负例及关闭连接 |
| DEMO-14D1 | 新 `api/account_labels/keycloak.py`；新 `tests/test_account_label_keycloak.py` | 一个 token 及每目标一个 lookup 共用整批五秒；精确 IdP ID/启用/Human、username 原样、附加字段丢弃 |
| DEMO-14D2 | 新 `api/account_labels/configuration.py`；新 `tests/test_account_label_configuration.py` | 默认关闭、可信 issuer、私有闭集配置和凭据不泄露；使用既有安全文件读取，拒绝不安全 TLS 配置 |
| DEMO-14E1 | 新 `api/account_labels/api.py`、`http.py`；现有 `api/authorization/http.py`；新 `tests/test_account_label_http.py` | 闭集请求/响应、标准认证事务、整批授权、no-store 与有界错误；真实中间件组合负例，无新 grant |
| DEMO-14E2 | 现有 `api/main.py`、`tests/test_access_http_mount.py`、`tests/test_account_label_http.py` | 生产/开发应用装配、挂载路径、同一授权对象；未配置来源与默认关闭 reader 的可用性区分，原接口不变 |
| DEMO-14Q3 | 本拆卡记录与 AUTOPILOT，共 2 路径 | 浏览器回归运行前提规划；插入 F8P，保留原断言与证据边界 |
| DEMO-14C1R2 | `api/account_labels/connection.py`、`tests/test_account_label_connection.py`、本记录和 AUTOPILOT | 单次解析优先 IPv4、IPv6-only 保留；仅一个连接，无回退重试，TLS 与期限保持 |

不修改 AuthenticationVerifier、Subject、已有连接/安全锁实现、迁移、权限 catalog 或 bootstrap。
源码与测试在同卡交付；数据库或浏览器环境不可用时明确记录，不把合成证据当真实通过。
挂载前覆盖完整负面矩阵和配置关闭路径；未通过必需读取边界测试不得启用。

## 前端卡（14E2 合入后，顺序依赖）

`src/` 表示 `apps/web/src/`；下表现有测试扩展名已核查，新文件特别标明。

| 卡 | 允许范围候选（另加本记录） | 验收 |
| --- | --- | --- |
| DEMO-14F1A | 新 `src/data/account-labels.ts`、`.test.ts` | 严格 DTO/请求集合对应、Unicode 原样、有界批次、跨会话成功/失败响应隔离，不持久化或扫描 profile |
| DEMO-14F1B | 新 `src/ui/use-account-labels.ts`、`.test.tsx` | 使用 F1A；稳定 ID 集合、顺序批次、会话/权限变化清空、退出/卸载/晚响应、无失败轮询或拒绝项探测 |
| DEMO-14F2A | `src/ui/AppShell.tsx`、`AppShell.logout.test.tsx`；`src/features/RealUserRuntime.tsx`、`.test.tsx` | 当前 Human 顶栏和当前用户；保留会话类型/代际，Service 与预览不查询 Human 标签，退出和晚响应隔离 |
| DEMO-14F2B | `src/features/RealRoleViews.tsx`、`RoleDisplay.test.tsx` | 角色成员/分配/影响的已知 Human 标签与失败回退；角色权限不自动赋予成员账号读取权，提交仍为稳定 ID |
| DEMO-14F3 | `src/features/RealSecurityDirectories.tsx`、`.test.tsx` | 人员目录/详情/人员选择；保留 UUID 搜索、原命令和 profile 独立权限；不改 IdP subject/provider/binding ID 标签 |
| DEMO-14F4 | `src/features/RuntimeInteraction.tsx`、`.test.tsx`；`ConversationActionPanel.tsx`、`.test.ts`；`RealBusinessPublication.tsx`、`.test.tsx` | 只替换原 eligible_target_ids 文案，显式 option value=UUID；确认/提交/恢复及资格断言保持 |
| DEMO-14F5 | `src/features/RealRuntime.tsx`、`.test.tsx`；`RealAgentDetail.tsx`、`.test.tsx`；`RealAgentRuntimeTest.tsx`、`.test.tsx` | Human 申请人/创建人/冻结人/受众标签；受众配置中的原 user_ids/role_ids 和角色标签保持 |
| DEMO-14F6 | `src/features/RuntimeEndUserFrame.tsx`、`.test.tsx`；`RealOrdinaryConversation.tsx`、`.test.ts`；`RealAgents.tsx`、`.test.tsx` | 门户/对话 Web/H5 当前账号与身份卡、创建者标签；原资料/会话权限和 saved.created_by 校验不变 |
| DEMO-14F7 | `tools/security-directory-browser.cjs`、`security-metadata-browser.cjs`、`security-granular-browser.cjs` | 脚本中的账号接口/会话 mock；保留目录零 profile 扫描、无联系方式泄露和授权负例，合成截图不作真实账号验收 |
| DEMO-14F8P | `tools/frontend-s6-attachment-browser.cjs`、`frontend-s6-instance-attachment-browser.cjs` | 附件浏览器启动兼容：显式已装浏览器、依赖目录不作源码文件读取；保留其余源码 hash 和原断言 |
| DEMO-14F8 | `apps/web/tests/s5-remediation-fixture.tsx`、`s6-attachment-fixture.tsx`、`s6-instance-attachment-fixture.tsx`、`test-lifecycle-ui-fixture.tsx`；`tools/frontend-s5-remediation-fixture-browser.cjs`、`frontend-test-lifecycle-browser.cjs` | 为 fixture 自带 fetch 补账号响应；保留恢复时总请求不增加等原断言，等初始账号读取结束再取基线，不过滤请求或减断言；原附件浏览器脚本重跑 |

后续发现超出清单的真实人员显示，先记录并拆独立卡，不漏报也不临时扩 allowed。
不推测 audit/engine/system 的无类型主体为 Human，不改内部 UUID 比较或授权逻辑。
所有 Web 卡运行相关回归与完整检查；浏览器卡关闭模拟服务后保存合成证据。
浏览器运行前提见 Q3：F7 三脚本与 F8 两脚本在原范围内支持显式已装 Chrome；不安装或升级依赖。
F8/F8P 源码快照仅排除 `apps/web/node_modules` 及其子项，其余源码/锁文件、dirtyPaths 和原比较保持。
适用脚本的 hash 在启动 Vite 前计算，避免失败遗留服务。F8P 仅准备启动，最终附件回归在 F8 运行。

## DEMO-14R — 私有客户端启用与本地部署

Q4 在运维实现前将辅助代码与离线测试按预算拆为下列私有卡，每卡预计两个代码/测试文件、约 300 行以内。
每卡仍先冻结私有 plan/allowed，保留测试与独立复核；具体脚本、配置、证据不提交产品仓库。
R0–R5 沿用 R 的私有属性，不走产品闸门；Q4 本身仅改本记录与 AUTOPILOT，运行原闸门。

| 私有卡 | 单一职责与前置 |
| --- | --- |
| R0 | 固定本地来源的有界运维传输与离线负例；默认不读取秘密或服务 |
| R1 | 使用 R0 只读核验环境、版本、最小能力、来源、证书与窗口；未知事实停止 |
| R2 | 固定只读状态查询与摘要，确认待办、在途及模型执行计数；明确保留检查覆盖范围 |
| R3 | 精确备份与切换回退辅助；复用原脚本的来源、锁、身份和健康规则，先离线验证 |
| R4 | 新专用客户端及服务身份的有限配置辅助；不修改旧客户端或旧账号，先离线验证 |
| R5 | 专用最小读取授权及有效权限回读辅助；禁止广泛管理权限替代，先离线验证 |

R1/R2 通过只代表相应只读检查；R3–R5 准备通过不执行启用或切换。R 最后统一复核前置并执行批准的本地操作。
权限机制的必要初始化仍以固定版本证据和已批准最小客户端边界判定；已有未知授权不能按全新初始化处理。
所有实现卡合入且相关检查通过后，先核验固定 Keycloak 版本支持的最小 realm 账号读取能力。
仅建立批准的专用客户端/私有配置，保留现有账号、introspection 客户端、绑定与授权；
无合适的最小只读能力、来源不明或实际权限比批准范围更宽时停止。
准备制品来源、配置关闭/专用读取权限撤销回退；核对在途请求，再按已授权流程最小部署并重启。
不得为便利更换证书、开启旧过期窗口、调用模型或触碰无关数据库/容器。
验证身份/历史保留、健康/来源、已登录 Human 与授权目录账号显示；原始账户、凭据和返回正文不入仓。
该卡私有，不走产品闸门；只有交接通过后才能创建 done/DEMO-14R，人工视觉确认仍独立。
母卡 DEMO-14 在 Human 确认实际显示后才标完成；不自动转入下一发布阶段。

## DEMO-14P 验证记录

实施前已读 AGENTS、canonical 来源、当前状态、相关契约/Figma映射/ADR、执行协议与AUTOPILOT，
核对 release/v1@7226a9c 和保护路径；private plan/allowed 已冻结。本卡无产品代码、测试删除、
真实客户端创建、凭据读取、服务操作或部署。提交后的原 gate 和独立复核结果另存私有交接。

## DEMO-14A 验证记录

核心服务复用当前认证 AccessApplication，整批授权后才读取绑定；自身无新增 grant，其他逐项精确 read。
engine_unavailable 保留 503；普通拒绝安全 403；数据库失败不隐藏，reader 缺失/失败或逾期诚实不可用。
默认 reader 关闭，批次端口接收统一五秒绝对时限；本卡未挂载、未创建来源配置或访问真实服务。
先红：新增测试因模块缺失收集失败；后绿：指定核心测试 24 项、ruff 与 mypy 通过。
原 gate/合入与真实外部时限验证仍属后续检查；后者由 14C/14D 的有界传输实现并验证。

## DEMO-14Q 预算细分

14A 原 gate PASS 后，在后续代码实施前核对网络和前端负面测试预算。
原 C、D、F1 分别细分为 C1/C2、D1/D2、F1A/F1B；自然排版下完整实现与测试预计超过单卡约 300 行。
不减少测试、不修改合同或授权；其余顺序依赖及 14R 本地启用边界不变。各卡先冻结实际 allowed。

## DEMO-14B 验证记录

绑定来源在原事务/安全锁内读取当前信任配置，参数化查询唯一 enabled Human/provider/binding，
再由原 typed resolver 复核同一 Human；来源歧义或失效不可用，数据库/解析异常不隐藏。
先红：仓储模块缺失导致两个测试文件收集失败；后绿：12 项单元测试通过，7 项专用数据库测试未配置而跳过。
根目录完整 ruff 检查仍为原 9 条问题，新文件无新增；mypy 3 文件通过。夹具只复用，不注册新插件。
本卡未挂载、未设置 DSN、未启动或访问真实数据库/IdP；原 gate、合入与实际数据库证据另行记录。

## DEMO-14Q2 预算细分

在相关实现前按既有装配与页面测试核对剩余预算：E 预计 330–420 行，F2 约 270–360 行。
将其分别拆为 E1/E2 与 F2A/F2B；其余 F3–F8 保持原范围。完整授权、会话竞态、
默认关闭与原请求载荷断言均保留；不重排无关源码，不减少测试以迁就预算。
本卡只更新规划，无 API、UI、权限、契约或部署变化。

## DEMO-14C1 验证记录

固定可信 HTTPS 目的地，正常证书/主机名校验与 TLS 1.2 下限；创建上下文前拒绝 keylog。
共享绝对期限覆盖 DNS、已登记的数值 socket 连接及 TLS 握手、状态行和响应头；无连接重试。
先红：模块缺失收集失败；后绿：11 项离线测试，含失败关闭、单次连接、持续临时响应、
慢响应头与有界 DNS；未访问真实服务。源码/测试类型检查和新路径 lint 通过。
原 gate/合入另存私有交接；该连接尚未装配到账号查询或真实服务。

## DEMO-14C1R 验证记录

C1 原 gate 合入后收到独立复核：批次内 CA 加载不可由 socket watchdog 中断，
且既有 resolver 会先启动线程再检查期限。新增本卡在 C2 前修正，C2 尚未实施。
连接必须注入预建的安全 TLS 上下文，构造/connect 先检查期限；上下文工厂在批次外运行。
新增过期连接零 DNS/零 socket 回归先红后绿；14 项离线连接测试通过，含阻塞 TLS 握手中断。
保留原断言与正常 TLS 校验，无真实服务、配置或部署变化；原 gate 证据另存私有交接。

## DEMO-14C2 验证记录

预建 TLS 上下文，固定 origin、闭集请求头/相对路径；同一绝对期限，无代理/重定向/重试。
响应限 65,536 bytes，校验声明长度、UTF-8/JSON/重复键/非有限数字并关闭所有资源。
标准 chunked 自行有界核验长度与 CRLF/终止，元数据也限额；不支持的 extensions/trailers 诚实不可用。
先红模块缺失，后绿 32 项内存 HTTP 回归（真实标准库解析器）；类型及新路径 lint 通过。
原 gate 证据另存交接；本卡无真实请求，固定 Keycloak 实际响应兼容性留给本地启用验证。

## DEMO-14D1 验证记录

固定受信 issuer 派生 token 与单用户路径，专用 client_credentials 每批仅交换一次 token。
所有 lookup 共享一个最多五秒的绝对 deadline；逐项失败无重试，到期后不继续未完成目标。
仅接受精确字符串 ID、enabled=true、非 Service 账号和有效原样 username，其余上游字段丢弃。
不安全外部路径段拒绝；正常 federation ID 编码为单段。TLS 准备在批次开始前完成。
先红模块缺失，后绿 41 项离线回归；类型/新路径 lint 通过，真实专用客户端尚未创建或启用。

## DEMO-14D2 验证记录

启动时仅从显式私有文件加载专用 reader；默认关闭、可信 issuer 精确匹配、闭集字段。
复用既有安全文件读取，拒绝符号链接/硬链接、非私有权限、相对或父目录路径及不安全 keylog。
不复用现有 introspection 客户端；错误不暴露凭据，未读取真实配置或访问服务。
先红模块缺失，后绿 35 项离线回归；另覆盖深嵌套 JSON 安全关闭，类型/lint 无新增问题。
真实客户端、私有配置及部署验收仍在 DEMO-14R；原 gate 证据另存交接。

## DEMO-14E1 验证记录

精确 GET 仅接收 1–10 个不同 canonical UUID；非空正文固定哨兵，错误只含有界 code。
复用原认证事务/安全锁/线程上下文与响应缓冲；全部响应 no-store/no-cache，未改凭据正文限额。
先红模块缺失，后绿 28 项新 HTTP 回归；相关认证/挂载/凭据回归共 136 通过、1 项专用 DB 跳过。
覆盖整批拒绝零来源调用、身份与事务上下文、回滚/提交失败无名称泄露；类型/lint 无新增问题。
独立只读复核无阻断；真实应用装配留 E2，原 gate 证据另存私有交接。

## DEMO-14E2 验证记录

生产/开发工厂统一装配；投影与来源复用同一认证对象及 DSN，启动不读取数据库或 IdP。
缺来源安全 503；有效来源且 reader 默认关闭时授权后返回不可用标签、零绑定查询。
受信配置的数据库/环境或 verifier issuer 不匹配则不开启 reader；显式注入须同一认证对象。
并行实现后验证：相关两文件 55 通过、1 项专用数据库跳过；类型与完整 lint 无新增问题。
覆盖代理/嵌套/root_path、未认证与服务身份、整批拒绝、旧 health；真实部署及显示留 R。
独立复核补齐已注入 verifier 的身份源匹配；两项新错配回归先红后绿。

## DEMO-14Q3 浏览器回归前提规划

只读核对发现原 Edge/默认 Chromium 启动前提不满足，而已有 Chrome 可用于合成回归。
源码快照还会把未跟踪 node_modules 符号链接当文件读取；保护链接不修改。
实施前插入 F8P 并明确 F7/F8 的有限兼容修正；不减少测试断言、源码与锁文件证据或请求计数检查。
本卡仅规划，不启动服务或浏览器；实际浏览器版本和合成证据限制在执行卡记录。

## DEMO-14C1R2 验证记录

本地部署配置仅发布 IPv4，但 localhost 的 IPv6 解析结果在前；原首地址选择会读不到账号。
同一次受信 host 解析结果中优先 IPv4，没有 IPv4 时保持首个 IPv6；只选择和连接一次。
不硬编码特定主机、不改 DNS/TLS/peer 校验、共享期限或增加重试。三项合成选择/失败回归先红后绿。
连接、传输、reader 相关回归 90 项通过，类型/lint 无新增问题；真实监听和读取仍留 R。

## DEMO-14F1A 验证记录

前端 client 仅接受 1–10 个不同 canonical Human ID；响应数量、顺序和闭集字段逐项匹配。
账号名按 Unicode scalar 校验并保留原样，禁止控制/格式/代理字符和首尾空白；无资料扫描或持久化。
复用原 HTTP 边界，当前会话/权限代际及到期状态在成功和失败后复核；旧 401 不清除新身份。
先红：模块缺失导致收集失败；新回归覆盖输入、DTO、Unicode、跨会话与取消边界。
完整 Web 检查、独立复核和原 gate 结果另存私有交接；此卡尚未接页面或访问真实账号。

## DEMO-14F1B 验证记录

共用 hook 仅按页面已有 Human ID 的稳定集合顺序分批，每批最多十项；整轮成功后显示。
真实订阅身份/权限代际，集合变化、禁用、退出或到期时立即隐藏；独立 scope 隔离 A→B→A 晚响应。
卸载与换轮取消请求，失败结束本轮，无轮询、重试、单项拒绝探测或持久缓存。
测试先因模块缺失收集失败，随后覆盖真实订阅、稳定重渲染、10/10/3 串行、失败和晚响应。
完整 Web 检查与独立复核、原 gate 证据另存私有交接；未接页面或访问真实账号。

## DEMO-14F2A 验证记录

顶栏保留完整已验证主体类型与会话代际，仅当前 Human 读取登录账号；预览/Service 不查询。
主标签显示账号名，稳定 ID 保留辅助显示；会话变化立即隐藏旧主体，晚响应不能覆盖新会话。
“我的工作”同样仅使用已验证 Human；原退出、路由、全局搜索和智能体配置上下文不变。
新增显示/缺失/类型及竞态回归先红后绿；完整检查与独立复核、原 gate 结果另存私有交接。
本卡无实际账号读取或部署，人工显示验收仍独立。

## DEMO-14F2B 验证记录

赋角色弹窗仅为原候选人员及原处理结果查询账号；关闭时不读取，角色和用户提交值仍为稳定 ID。
业务角色成员与平台权限影响预览显示账号及完整 ID，仅查询当前角色有效成员；不可用时诚实回退。
没有从角色权限推导人员读取权限，不扩大候选集合，不改变权限矩阵、生命周期或停用保护。
四项新增显示、回退和原 ID 载荷用例先红后绿；相关回归 17 项通过，原中文化断言保留。
完整检查、独立复核与原 gate 结果另存私有交接；未请求真实账号或重启服务。

## DEMO-14F3 验证记录

人员目录、选择、详情与启停确认显示账号及完整稳定 ID；搜索、路由、选项和命令仍使用原 ID。
只为已成功读取的 Human 查询；未读取、拒绝和非 Human 不按路由猜测身份，读取失败诚实回退。
绑定事实复用父级标签，不追加人员读取；身份源、绑定、外部主体和组织标识保留。
个人资料仍独立授权，没有新增资料扫描；原确认、未知结果及最后管理员保护保持。
新增回归先红后绿，文件 37 项通过；完整检查与独立复核、原 gate 另存私有交接。

## DEMO-14F4 验证记录

任务转交、对话动作和业务测试仅查询原匹配动作的可选人员；选项显示账号及完整 ID。
所有人员选项显式使用原 UUID 作为 value；原候选、资格、修订、确认和提交载荷保持。
对话确认与业务恢复不额外查询历史目标；恢复仍沿用原请求及请求键，无自动重发或权限推导。
新增回归先红后绿，相关四文件 61 项通过；原未知结果、恢复、字段和请求次数断言保留。
完整检查、交叉复核和原 gate 结果另存私有交接；没有实际业务、账号或服务操作。

## DEMO-14F5 验证记录

申请人、创建人和冻结人显示账号及完整稳定 ID，仅按成功读取的对应视图查询已知人员。
测试入口只查询已保存 users 受众、最新只读配置和当前 Human；角色 ID 与未保存输入不参与查询。
配置比较、来源快照、请求、修订与恢复继续使用原 UUID；不把资源或追踪标识当作人员。
新增回归先红后绿，相关四文件 103 项通过；账号订阅置于显示子组件，原生命周期测试与断言保留。
完整检查、独立复核和原 gate 证据另存私有交接；未读取真实账号或部署服务。

## DEMO-14F6 验证记录

门户与普通对话仅为已验证当前 Human 读取账号；Web/H5 顶栏和身份卡复用同一次标签结果。
完整 UUID 保留辅助核对，原会话归属、附件 actor、导航与请求值不变；身份未核验时不显示旧账号。
创建窗口仅查询当前创建者，关闭时禁用，不查询目录中的历史创建人；原创建响应核验保持。
新增回归先红后绿，相关三文件 31 项通过；原测试名称和断言保留。
完整检查、独立复核和原 gate 另存私有交接；真实账号及部署仍留 R。

## DEMO-14F7 验证记录

三组安全页面浏览器夹具仅为已知人员返回合成账号，保留全部既有授权、资料、并发和恢复断言。
目录、资料和权限影响预览验证账号主标签与完整 ID，覆盖不可用、拒绝、无资料扫描和原选项值。
支持显式已安装 Chrome，默认选择不变；来源摘要包含账号客户端和订阅，真实接口始终隔离。
三组浏览器共 41 项检查通过，控制台、未预期请求和跨来源请求均为空，临时端口已关闭。
全量 Web 182 文件 2835 用例及 lint、类型、构建通过；独立复核、原 gate 和合成证据另存私有交接。
本卡不代表真实账号或人工视觉验收；部署仍留 R。

## DEMO-14F8P 验证记录

两组附件浏览器支持显式已安装 Chrome，未配置时仍使用原 Edge；记录实际版本和选择方式。
源码摘要只排除依赖目录及其子项，其他源码与锁文件保留；摘要准备先于服务启动。
会话附件 18 项和实例附件 21 项原断言及顺序保持，原检查记录、隔离与清理逻辑不变。
两脚本语法、差异与基线检查通过；完整 Web 182 文件 2835 用例、lint、类型和构建通过。
本卡没有启动浏览器或真实服务；附件完整回归在 F8，原 gate 与独立复核另存私有交接。

## DEMO-14F8 验证记录

四组夹具仅为已知合成人员返回闭集账号，原请求完整计数；门户与创建者、配置人员显示账号和稳定 ID。
浏览器兼容仅排除依赖目录摘要并支持显式 Chrome；生命周期保留源码前后比较及全部原恢复断言。
S5 首次运行发现旧合成配置缺少现行访问选择器与测试受众，按现行合同补齐后全部原场景通过。
两附件、S5、生命周期完整及恢复阶段共 46 项检查通过；恢复涵盖五项存储故障和三项任务恢复，未过滤请求。
Web 182 文件 2835 用例、lint、类型、构建、基线与差异检查通过；临时端口关闭，合成证据及原 gate 另存交接。
未接触真实账号、模型或服务部署；下一步仅 R 的专用客户端与本地部署，人工视觉验收仍独立。

## DEMO-14Q4 预算细分

F8 原 gate 合入后，运维辅助与失败恢复测试预计超过单卡预算，实施前细分为 R0–R5。
不压缩实现或减少负例以迁就预算；每步先冻结允许范围，前置不成立不执行依赖步骤。
全部实际启用与切换仍集中在 R；完成标记、原始证据保护、真实验收及 Human 视觉边界保持。
