# V1 Mac 恢复：环境验证与 C5 执行边界

日期：2026-10-08。TASK：恢复暂停交接、建立 Mac 工具链、验证隔离基础服务，优先核对 C5。
STATUS：**FAIL**。工具链、保护核验和有界基础检查完成；真实平台 Runtime 门禁超时，
环境尚未获得完整准入，停止后续研发。C5 另有日历资格和未批准 CR 阻塞。
BRANCH：`codex/mac-resume-20261008`。
起始提交：`d4d93e0e2cb070184bbae17afbb7a2d6d9edd8c0`。
测试修复 checkpoint：`1cdda8b9474f12f589e4468085b6998278c31237`。
启动等待修复 checkpoint：`ac0ccacf01056f283d0012401caf41725c35524e`。
本记录/CR 提案的 checkpoint 由 Git 历史定位，不将自身提交号写入自身。

## 授权、来源和保留边界

用户授权恢复工具、Mac 原生依赖、固定镜像和隔离验证；通过环境验证后按正式计划核对 C5。
用户保留安全权限、付费、新协议与真实模型调用边界，禁止 push/PR、删除/重置历史资源。
本次只改变三份已提交且不在保护清单中的测试，以及新增本记录和 C5 CR 提案。
没有公共契约、权限、迁移、产品代码、Figma、冻结版本或依赖准入变更。

已读来源：

- `AGENTS.md`、`docs/baseline/README.md`、`CONTEXT.md`、保护中的 `docs/PROJECT_STATUS.md`。
- baseline Product / Domain / Architecture / UI / Frozen UI / Tech Stack / Dependency /
  V1 DoD / Execution Protocol；ADR README、0001、0005、0006。
- [暂停交接](V1-pause-and-mac-handoff-20261006.md)、[正式执行计划](V1-reuse-first-execution-plan.md)、
  [S6 完整交付计划](S6-complete-delivery-plan.md)、S6/S7 实施与既有插件页面/实例附件记录。
- `contracts/business-modeling.v1.md`、`contracts/workflow-runtime.v1.md`、
  `docs/frontend/` 正式映射与路由覆盖、GATE-WF-01、GATE-DSH-01 及权威 manifests/locks。

执行 P0 Frozen Baseline/ADR > P1 Figma > P2 Contracts/Schemas > P3 Code > P4 Test > P5 assumptions。
遵循显式路径暂存、完整 staged diff、保护清单复核及本地 checkpoint；不将环境验证提升为 V1 验收。
没有发现需选择解释的 P0/P1/P2 冲突；C5 的实际能力缺口按门禁保留。

## 起始核验与旧工作归属

起始分支为 `codex/s5-remediation-real-test-delivery`，HEAD 与暂停交接基线完全相同。
确认 42 条既有 modified/untracked 文件、41 条保护路径、9 份暂停原稿，全部 SHA-256 匹配。
42 与 41 的差项是 `apps/web/tsconfig.tsbuildinfo`，本次也保护其原字节。
未发现无法归属的后续改动；新增本次任务分支后，没有改写旧工作。
完整清单和散列在 `.local/mac-resume-20261008/start.json`，最终复核另存 `final-preservation.json`。
测试 checkpoint 后保护 41/42、原稿 9、锁/manifest 5、原备份 2 全部再匹配，暂存区为空。

两份历史 custom-format 数据库备份已校验并恢复到本次新隔离库内的新数据库：

| 原备份 | SHA-256 | 新验证库 |
| --- | --- | --- |
| postgres.dump | `bbafc1944ec8bc5ea4128f836fe0985082f95689ea234eaded8ec52bb64256c4` | macresume_backup_verify_0 |
| s1_identity_test.dump | `5200d0612ff5d364b82d533821d9fee7d5d4121d0bd28847df03ab8dde6c1faa` | macresume_backup_verify_1 |

两者规范化逻辑散列均仍为 `72a27c4312bb8103bb92ff7d884024a720c9d4c21da969133b36d36678299a29`。
这是历史测试后的空快照，不称为生产数据备份。没有覆盖任何既有数据库。
原备份路径、manifest 与九份原稿均保留。

## 官方工具链和原生依赖

安装范围是忽略的 `.local/mac-resume-20261008/`，没有替换系统 Python 或修改全局 shell 设置。
原始 Windows `node_modules`、`apps/web/node_modules`、`apps/api/.venv` 已逐项散列，
完整移存本次 `windows-dependencies/` 后原位重建 Mac 依赖；没有删除原副本。
移存后 6,265 / 37 / 3,977 项文件或链接再核验，差异均为零。

| 工具 | 项目要求与实际安装 | 来源/验证 |
| --- | --- | --- |
| Python | 3.12.7，原生 arm64 | `uv python install 3.12.7`；实际 CPython 版本/架构验证 |
| Node | 24.13.0，原生 arm64 | nodejs.org 固定 tar 与官方 SHASUMS |
| pnpm | 10.28.2 | 固定版本，官方 npm registry、本地 prefix |
| uv | 0.11.7，aarch64-apple-darwin | Astral 官方 GitHub release 与 API asset digest |

Node tar SHA-256：`d595961e563fcae057d4a0fb992f175a54d97fcc4a14dc2d474d92ddeea3b9f8`。
uv tar SHA-256：`66e37d91f839e12481d7b932a1eccbfe732560f42c1cfb89faddfa2454534ba8`。
Python 使用 uv 官方提供的 Astral python-build-standalone，来源说明见
[uv 官方 Python 安装文档](https://docs.astral.sh/uv/guides/install-python/)。
Node / pnpm / Python / uv 的要求分别来自 `.node-version`、packageManager、pyproject、CI。

`uv sync --locked --all-groups` 与 `pnpm install --frozen-lockfile` 成功。
Python 扩展和前端 lightningcss/rolldown 原生绑定经 `file` 核验为 Mach-O arm64，
证据 `native-python-extensions.log` / `native-node-extensions.log`。
`pnpm-lock.yaml`、`apps/api/uv.lock`、`infra/images.lock` 以及 package/pyproject 原始散列未变。
本地 `env.sh` 可加载固定工具路径，环境不是全局默认。没有为迁移升级任何锁定包。

## Docker 与隔离基础服务

主机 arm64、32 GiB、10 个逻辑核；Docker Desktop 4.94.0 (241994)、Engine 29.8.2，
Compose 5.5.1。实际 VM 10 核、约 7.75 GiB，磁盘空间充足。
起始 Mac Docker 无容器、卷或镜像。Desktop 短暂状态与 API 不一致后复核为 running。
有实际 Docker API/health、镜像身份和服务测试；没有修改资源或任何安全设置。
这只满足本次有界验证，不等于完整 RAG 资源门禁。

固定镜像保持原仓库锁定身份；Apple Silicon 上实际运行 **linux/amd64 模拟**：

| 镜像 | 固定 digest |
| --- | --- |
| postgres:16-alpine | `sha256:1a66d744c1b459e13b05a8fca341da84cb63383e99ce262210efee5a319d4551` |
| flowable-rest:8.0.0 | `sha256:85fdcc11ef434cd49a4e5e101054390caa740096c5f75feeeecb26bdcc2f81d6` |
| keycloak:26.7.4 | index `sha256:82a77884f3af238beab1e7afd63b5f530e1b5c0590bd7aa60b40a40463e29b2c` |
| node:24.13.0-bookworm-slim，仅批准 DSH 测试 | `sha256:46feb5752989c05b8606e6323fbbc3db667d14ade1c24f5d0d44d9ca9909d607` |

Keycloak 明确选用 AMD64 child `sha256:3d911baa186f352563854039b95f21a7e2c01c76b527fdc64f24a0885b927bdf`；
未因 index 有 arm64 child 就切换运行身份。`image inspect --platform linux/amd64` 与运行身份日志已保留。
没有 latest、候选 LiteLLM/RAGFlow 启动或准入；拉取成功不代表引擎/安全/全栈门禁通过。
既有镜像安全扫描局限保留，未宣称新增扫描通过。
固定 PG 镜像内实际 server 为 PostgreSQL 16.15 / x86_64-musl / UTC，
见 `postgres-server-runtime.log`；旧 custom dump 已用该环境的工具实际恢复核验。

所有运行资源都是本次新建、loopback 或 network-none 范围：

- `macresume-20261008-s1`：单个测试 PG，loopback 55432，tmpfs 数据目录，供完整后端回归。
- `wf-gate-290f968b1516`：仅 Flowable 与其 PG；真实 smoke 和 C5 探针后已 stop，卷保留。
- `wf-gate-96e05987b606`：仅 Flowable 与其 PG；平台 Runtime 门禁超时后已 stop，卷保留。
- `macresume-20261008-identity`：仅 Keycloak 与其 PG；OIDC/JWKS/重启验证后已 stop，卷保留。
- `macresume-20261008-dsh-contract`：固定 Node Linux 容器、network none、repo 只读挂载，EXIT 0 后保留。

没有 `down -v`、rm/prune、重置旧容器/卷或启动全部历史容器。
最终唯一仍运行的服务是本任务测试 PG；其四个数据库均已 custom dump，另建四个验证库
实际恢复后逐库逻辑散列匹配。快照、无 role password 的 globals 和 mode 600 manifest 保留于
`.local/mac-resume-20261008/pg-snapshot-after-validation/`，日志 `postgres-final-snapshot.log`。
测试库快照包含超时结束后的现状，不称为成功验收或生产恢复备份。
没有删除源数据库或验证库；保持 PG 运行以保留当前 tmpfs 内容，停止/重启/系统重启会丢失该临时内容，
恢复需使用已验证快照。其他本次服务均已停止或 EXIT 0，容器和命名卷保留。
最终 inspect：Flowable 与 PG 均 OOMKilled=false，无 State.Error；无法据此判定超时根因。
测试凭据只用既有 synthetic fixture，局部 env 保持本地权限；没有收集用户密钥或真实模型调用。

## 实际验证及本次修复

| 检查 | 结果 | 原始证据（`.local/mac-resume-20261008/` 下） |
| --- | --- | --- |
| baseline | PASS | baseline-handoff.log |
| S0 | PASS_WITH_LIMITATIONS，组织镜像与候选依赖仍未准入 | s0.log |
| workflow boundary | PASS，1,003 code files | workflow-boundary.log |
| Compose config | PASS | compose-config.log |
| 前端 CI | PASS：lint/typecheck、512 tests / 82 files、build | frontend-ci-exact.log |
| 前端 anti-drift | mock production build 29 PASS / 0 FAIL；负向自测 1 PASS | frontend-antidrift-mock-resume.log、frontend-antidrift-self.log |
| 既有 C5 配置页面 | 9 组 PASS；Chrome + bundled Playwright，HTTP double | c5-existing-page-browser.log |
| API/tests mypy | PASS，560 files | backend-mypy-final.log |
| 全量 Ruff | FAIL：24 条均在保护的暂停 DeepSeek 草稿；未改写 | backend-ruff.log |
| 适用 Ruff | PASS，显式排除上述两份保护草稿 | backend-ruff-final.log |
| 后端完整适用回归 | 1,577 PASS / 1 FAIL，共 1,578；失败为真实 API 启动等待解析空 503 | backend-full-project-path.log / .xml |
| 修复后整份模型治理 HTTP 测试 | 11 PASS，56.23 秒；不加载诊断 plugin | model-governance-http-fixed.log / .xml |
| Workflow adapter contract | 23 PASS（含 capability adapter）；修改文件最终 22 PASS | workflow-adapter-contract-mac.log、workflow-adapter-contract-final-authorized.log |
| 两份修改测试静态检查 | PASS | workflow-test-mypy-fixed.log、workflow-test-lint-final.log |
| 真实 Flowable smoke | 六组 PASS，85.22 秒 | flowable-smoke.log；对应 workflow-gate result.json |
| 真实平台 Runtime Flowable 门禁 | FAIL，六组前置 PASS，18 项子套件未取得完整结果，既定 180 秒 TimeoutExpired | flowable-platform-runtime.log；wf-gate-96e05987b606/result.json |
| DSH 固定 Linux 公开测试 | 30 PASS / 0 FAIL；platform double，无模型 | dsh-linux-public-tests.log |
| Keycloak 基础验证 | 26.7.4、public OIDC/JWKS、无认证 admin 401、重启保持 JWKS | keycloak-verification.json |
| 两份历史 PG 备份新库恢复 | PASS，逻辑散列匹配 | backup-restore.json |
| 最终测试 PG 四库快照/新库恢复 | PASS，四份源/恢复逻辑散列逐一匹配 | postgres-final-snapshot.log；pg-snapshot-after-validation/manifest.json |

三份最小测试修复：

- `apps/api/tests/test_conversation_attachments.py`：补充响应 dict 类型断言，显式保存 UUID 幂等键；
  修复现有 mypy 类型不明确，不改变原并发/持久化/状态断言。
- `services/workflow-adapter/test_workflow_adapter.py`：Mac 对“已 bind、未 listen”端口返回超时，
  与既有失败场景期望的 connection refused 不同。选定临时 loopback 端口后关闭 socket 再请求，
  保留 error code、trace 和禁止盲重试断言；补充异构 expected tuple 类型注解。
- `apps/api/tests/test_model_governance_http.py`：既有有界启动等待除了 OSError，也等待
  暂态空响应的 JSONDecodeError；必须取得真实 200 才 ready，启动次数和超时不变。
  启动后 JSON 仍严格解析，持久化一致性与真实撤权 403 的原断言全部保留。

四份暂停模型相关测试仍按原交接排除：test_provider_boundary、test_provider_http、
test_deepseek_protocol、test_agent_model_policy；不将排除解释为通过或恢复真实模型。
修复后重跑完整受影响文件，未再次执行整个 1,578 项套件；不将两次运行合成一次全量绿色。
真实平台 Runtime 接线已执行但门禁未通过；未取得其完整子套件结果。未 run 真实 SSO/federation、外部通知或模型、完整 RAG
及人工视觉验收；截图已查看但不代替人审。

## 原始失败、修复及未绕过项

原始失败日志全部保留，不仅保存最后一次绿色结果：

- 沙箱 `sysctl` / process 读取 `Operation not permitted`；Docker socket `permission denied`、
  Git ref lock `Operation not permitted`、curl 官方域名 `Could not resolve host`。
  正常已授权命令通过工具的标准升级审批执行，无安全设置变更，无自动审批拒绝后绕过。
  最终 adapter 测试的 loopback bind 在沙箱报 `PermissionError: [Errno 1] Operation not permitted`，
  保留失败日志后同一测试通过标准工具审批重跑。
- 第一次前端 CI 的子进程选到环境 fallback pnpm/Node，修正本次本地 PATH 后按项目固定版本全量重跑。
- 首次 anti-drift 对 API-mode build 运行，27 PASS / 2 FAIL，缺 live backend；明确 mock build 重跑。
  用户中断后的首次 mock preview 连接失败也保留；重建受控 preview 后 29 PASS。
- 首次 adapter contract 21 PASS / 2 FAIL；保留 Mac socket 诊断及修复后 23 PASS。
- API mypy 最初 3 条类型错误；两份测试修复后的检查通过。全量 Ruff 保护草稿错误仍然存在。
- C5 首次探针 startup `RemoteDisconnected`；只增加有界只读 readiness 等待后重跑。
  两条实际 calendar/timezone 500 仍作为缺口保留，未重试引擎写入掩盖能力失败。
- 用户中断留下的 `backend-full.log` 无最终 summary，不算完成；继续后的独立完整执行使用
  `backend-full-resume.log`。本次 runner 遗漏原记录的 API/tests PYTHONPATH，child process 导入
  返回 `ModuleNotFoundError: No module named 'test_access_http'`；已确认同样配置路径后导入正常。
  对本次拥有的 pytest 做优雅 SIGINT，保留 1,078 PASS / 1 FAIL / EXIT 2 及 XML、明确中断原因。
  该运行不算完整通过。更正本地 runner 后整套 1,578 项重新执行，使用新日志名，不覆写旧日志。
  没有为这项环境遗漏修改源码或测试断言；API/tests 路径依据原实例附件和 C5 页面复现记录。
- 更正 runner 的完整执行最终 1,577 PASS / 1 FAIL：
  `json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)`。
  两次独立定向诊断均复现，原始只读 HTTP 错误为启动期间空 body 的
  `HTTP 503 Service Unavailable`，当时尚无 uvicorn 响应头。
  本地诊断 plugin 仅记录并重新抛出原异常，不改变 HTTP/进程参数或安全配置。
  最小启动等待修复后诊断 1 PASS，随后无诊断 plugin 的整份文件 11 PASS；
  真实 ready、重启持久化和撤权仍由既有断言验证，没有以重试跳过授权失败。
- `flowable-platform-runtime` EXIT 1，原脚本捕获并打印的原始错误为
  `FAIL TimeoutExpired:Command '['` 开头的 pytest 子进程异常；完整实际打印内容在原始日志。
  脚本本身将异常截到 200 字符，故其文本未包含异常末尾；固定源码的子进程 timeout 为 180 秒。
  收集阶段确认 18 项，超时未写 `platform-runtime.xml`；不推定通过数、不伪造完整 traceback。
  总执行 259.43 秒，六组真实引擎前置 PASS 后子套件超时；实际失败保留为 FAIL。
  原容器日志、固定镜像、Compose/源码散列和停止状态已保留。没有放宽 timeout、降低断言、
  改用新 digest/native image、增加资源或修改安全配置；根因尚未确定，不能把无 OOM 当作容量通过。
- 本地保护核验 helper 曾误用 strip，移除了 Git porcelain 首个状态空格，错误显示 `pps/...`。
  原 FAIL 文件保留；改为 rstrip 后复核 PASS，两次真实保护散列一直匹配。
  原因及修正证据见 `audit-helper-correction.json`，不隐去核验工具本身的错误。

## C5 实际结果、门禁与 next ready

固定 Flowable 公开 REST 真实验证：非中断边界 timer、原 Task 完成取消 timer、
暂停期间不触发/恢复保留绝对到期并一次继续、有限 ISO 重复、显式 offset 的绝对时间。
这些不是通用 SLA/日历/触发/通知意图平台闭环。
实际 custom business calendar 与每计划 DSTZONE cron 启动返回 500；官方固定源默认只注册
duration / dueDate / cycle。完整工作日、节假日、独立 IANA/DST 仍需成熟公共方案资格；
已有保留 dueDate 的暂停/恢复行为已实测，不能扩大为冻结剩余工作时长。
Workalendar 17.0.0、holidays 0.105、BusinessTimeDelta 1.0.1 只读比较已纳入 CR，未安装或准入。
候选源码身份读取返回 `curl: (56) The requested URL returned error: 403`，实际日志保留，
未猜测完整提交号，也未改变安全或网络设置。

已准备 [CR-S6-C5-001](CR-S6-C5-001-generic-runtime-closure.md)，状态 PROPOSED。
具体包含 opt-in Blueprint、typed Manifest/配置、独立授权、平台 journal/Outbox/Inbox 与
通知意图提案，兼容、拒绝、真实验证和回退；不得绕过日历资格或候选依赖门禁。
按 Execution Protocol “prepare a Change Request and stop for approval”，该有界 CR 尚待审批。
另外本轮真实平台门禁失败，审批也不能绕过失败或令环境自动准入。
普通只读成熟日历研究可继续；未经审批不实施新公共契约、权限、schema/migration 或依赖变更。

S6 保持 incomplete；S7 NOT_STARTED；Gate A NOT_PASSED；Gate B NOT_STARTED。
next ready：先只读定位真实平台 Runtime 超时并在原门禁下取得有效结果；保留所有原始失败。
环境验证通过、具体 CR 获批且选定成熟日历方案合格后，才进入 C5 真实平台执行接线。
本轮只交接，不自动启动下一阶段；没有 push、PR、真实模型调用或外部通知发送。
