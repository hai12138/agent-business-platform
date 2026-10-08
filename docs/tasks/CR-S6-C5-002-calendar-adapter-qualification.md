# CR-S6-C5-002 — Calendar compatibility and failed qualification

状态：**PROPOSED / DECISION_NOT_READY；暂不建议批准新增 Ruby 运行栈**。2026-10-08。
现有 CR-S6-C5-001 A1+A2+A3 继续有效，不重复请求批准。
本文是可审查的兼容/差异材料，尚未应用新增运行组件；完整 Calendar / C5 仍 BLOCKED。
最新用户指示是暂不引入 Ruby，先独立复核和继续原计划独立实施；普通研究/隔离资格不需重批。

授权边界以 [V1 执行计划](V1-reuse-first-execution-plan.md)第 29–34、49–56 行及
已批准 CR001 为准。既有产品范围内的普通成熟组件选型、技术设计和实现不逐项
重复请求批准；全部适用资格通过、精确变更记录经评审并完成不可变快照晋升后，
可依既有授权接入。本文 PROPOSED / DECISION_NOT_READY 仅保留实质例外的提案状态，
不构成普通技术消费的额外审批门禁。当前候选仍未通过完整资格，不可消费。

最新实际检查点 `091fd71` 已修复 UTC 人工边界、日期范围和 audit 三项 P2，
源绑定的原生 ARM 与模拟 AMD 各 73 项通过；完整资格仍 FAIL，新增 Monrovia 真实营业
边界早 30 秒的 pytz 原始失败保留。后续 `63e4ee6` 已用同一固定 TZIF 的标准库
ZoneInfo 严格往返映射修复该缺陷，保留 1970–2038 诊断范围；ARM/模拟 AMD 各
79 项及 13 项边界、同进程旧新旧重放和 62 项工具测试通过，详见
[映射修复](S6-calendar-zoneinfo-mapping-20261008.md)。完整 artifact/许可/安全/运维
资格仍未通过。Linux artifact、ODbL/ACSL、构建来源与安全
依赖边的准确决策材料见 [Linux 决策包](S6-calendar-linux-decision-packet-20261008.md)。
不晋升或消费当前未合格 snapshot；以下早期候选记录保留各自历史版本的证据。

## 已完成的具体诊断

依据 [V1 R07](V1-reuse-first-execution-plan.md)、
[批准的 C5 CR](CR-S6-C5-001-generic-runtime-closure.md)、
[Tech Stack](../baseline/TECH_STACK.md) 和
[Dependency](../baseline/DEPENDENCY_BASELINE.md)，先验证冻结组件的公开能力。
使用现有启动入口、新 ARM project/volumes 和新生成的合成测试身份；保留所有旧资源。

固定镜像 `flowable/flowable-rest:8.0.0` 的 ARM 实际 image ID / digest：
`sha256:c17c32718ea3ac056002eb155d4714df75d7294dec8210f22745e7cede89df11`。
固定源提交 `0779d68e5a3385b74d8acb8bc37901ff54513249`；engine REST 报告 8.0.0。
实际诊断 **12 组 PASS_WITH_LIMITATIONS**，其中能力拒绝和静默忽略均显式保留为阻塞。
这不是完整 Calendar 资格通过。

| 输入 / 公开响应 | 原因与精确边界 |
| --- | --- |
| 注册 `duration` / `cycle` | 启动 201，公开 timer-job 存在 |
| `businessCalendarName="qualification-holidays"` 或 `advancedCycle` | 启动 500；默认 manager 只有 duration / dueDate / cycle，不存在请求的名字 |
| `0 0 9 ? * MON-FRI DSTZONE:America/New_York` | 500；第七 token 是可选 YEAR，DSTZONE 被当作 year 解析 |
| `0 0 9 ? * MON-FRI * DSTZONE:America/New_York` | 201，但第八 token 被忽略；不是修复时区 |
| 同一七字段表达式，无后缀 / New York / Tokyo / `VER:2` | 四个 dueDate 都是 `2026-10-08T09:00:00Z`；不同当地 09:00 不应对应相同 UTC |
| offset `timeDate`，2027 春季与秋季两次 01:30 | 精确绝对 UTC 正确；不证明 IANA 规则或 gap/fold 策略 |
| elapsed 非中断 / 提前完成 / suspend-resume / R2 | 原 Task 保留、未到期取消、保留 dueDate 恢复一次、两个不同引擎任务均通过；不证明平台 occurrence 或通知意图已接线 |

固定官方源直接支持上述解释：

- [默认 manager 注册](https://raw.githubusercontent.com/flowable/flowable-engine/0779d68e5a3385b74d8acb8bc37901ff54513249/modules/flowable-engine/src/main/java/org/flowable/engine/impl/cfg/ProcessEngineConfigurationImpl.java)。
- [CycleBusinessCalendar](https://raw.githubusercontent.com/flowable/flowable-engine/0779d68e5a3385b74d8acb8bc37901ff54513249/modules/flowable-engine-common/src/main/java/org/flowable/common/engine/impl/calendar/CycleBusinessCalendar.java)
  与 [CronExpression](https://raw.githubusercontent.com/flowable/flowable-engine/0779d68e5a3385b74d8acb8bc37901ff54513249/modules/flowable-engine-common/src/main/java/org/flowable/common/engine/impl/calendar/CronExpression.java)。
- [AdvancedCycleBusinessCalendar](https://raw.githubusercontent.com/flowable/flowable-engine/0779d68e5a3385b74d8acb8bc37901ff54513249/modules/flowable-engine-common/src/main/java/org/flowable/common/engine/impl/calendar/AdvancedCycleBusinessCalendar.java)
  与 [Spring factory](https://raw.githubusercontent.com/flowable/flowable-engine/0779d68e5a3385b74d8acb8bc37901ff54513249/modules/flowable-spring/src/main/java/org/flowable/spring/SpringAdvancedBusinessCalendarManagerFactory.java)。

Advanced 类处理自己的 DSTZONE/VER 标记，默认 cycle 没有使用它。Spring factory
把 Advanced 实现注册在 **`cycle`** 名下，不是 `advancedCycle`；请求后者的 500 不能
证明固定源的 Advanced 不存在或不能配置。启用该公开 factory 会改变冻结 engine
配置，需要精确范围与资格；它不直接补齐 holiday/working-hour 算术，也不是现有
镜像已提供的公开 REST 配置。不能由默认镜像失败推断所有 Java/Flowable 方案不可行。
未启用实现内部 Java seam、改镜像或注册一个虚假的工作日历。

原始证据（忽略目录，不提交生成文件）：
`.local/workflow-calendar/armdev-c5-calendar-269df513b06c/result.json`；SHA-256
`d469c710fdcd3188d21117647aa429fa1db8d60d6a9b0e6eb5663108561d2b6e`。
所有请求/响应、失败 run、启动/停止日志和资源都保留；仅该新 project 的服务已停止。

## 已执行的成熟 Python 候选资格

正式计划允许“recorded ownership, provenance and resource/safety boundaries”下的
未准入精确 artifact **隔离资格验证**。这一步已经执行，无需再次批准普通研究；
它没有安装到产品环境、改 lock、签发资格或提升依赖状态。

[候选记录](S6-calendar-candidate-qualification-20261008.md)固定五个官方 wheel 及其 SHA-256。
BusinessTimeDelta 1.0.1 / holidays 0.105 / pytz 2026.5 / dateutil 2.9.0.post0 /
six 1.17.0 在批准的 Python 3.12.7 上离线执行。
**11 项 5 PASS / 6 FAIL**：有限或空假日集 TypeError、gap/fold 无显式拒绝、
跨午夜正向错误、逆向 OverflowError。新来源校验副本复现相同失败。
原矩阵未降低，未添加哨兵假日、自己的规则引擎或上游补丁。
其他完整历史/大输入/运维/安全/许可证门禁仍未通过。

gap/fold 两项只证明 `WorkDayRule` 的默认 `localize` 不符合 reject 策略；不能据此
否定整个 Python 路径。新增四项固定 `pytz` 公开 `localize(is_dst=...)` 诊断 **4 PASS**：
`None` 分别抛 NonExistentTimeError / AmbiguousTimeError，`True/False` 将同一个
New York 01:30 明确映射到 05:30 / 06:30 UTC。原 11 项仍为 5/6；合并 15 项 9/6，
总资格仍 FAIL。受控策略薄适配有公开 API 基础，但不会修复有限假日/跨午夜算术缺陷。
新证据 `calendar-packet-public-dst-policy/behavior-result.json`，SHA-256
`735857161d05231ee3f4b9aaa53f777dd17480530cf44430166421a324a1e333`。

最新结果 `.local/s6-c5-runtime-20261008/calendar-packet-source-verified/behavior-result.json`；
SHA-256 `24c2f1d17d17fa6bd44f4db5712bc8d950233d3ac441534f1ab42f61d0c33ef5`。
这组候选不能用于 C5 freeze/activation/dispatch。

## 后续两组有界实测与最小 Python 目标

按既有 R07 隔离资格授权，完成两组固定公开组件的实际执行，详见
[mature-component 记录](S6-calendar-mature-selection-20261008.md)。未安装到产品、改锁、
改上游或签发正向资格，也没有引入 Ruby 或第三组候选。

- **opening-hours-py 2.1.4 + pytz 2026.5：30 PASS / 0 FAIL / 0 BLOCKED**。
  原十一项保持，新增任意工作分钟、break/shift、到达关闭边界、DST 当天区间、
  已知 UTC fold 时刻及逆向、历史重放、无效/极端输入、有界终止和隔离负例。
  公开 naive `intervals()` 负责规则与假日/跨午夜区间；薄映射只调用公开 pytz 策略、
  截取区间并累计 UTC elapsed 时长。它是诊断工具，不是获准产品时长策略或调度器。
- 原生 timezone 路径另有 **2 FAIL**：gap 被推进、fold 被默认选择，未满足 reject。
  固定源使用 chrono-tz 0.10.4；其内嵌 IANA 版本尚未核实，不能冒称外部 2026e。
  选用 naive 路径才由固定 pytz 2026.5（报告 2026e）承担显式本地时间政策。
- **pandas 3.0.6：0 PASS / 1 启动 FAIL / 29 BLOCKED**。正常公开 import 在 NumPy.random
  处超过原三秒门限；没有实际完成算术矩阵。固定源整数小时/关闭边界约束不能写成
  实测算术失败；没有绕到私有模块或自写分钟引擎。

最终 opening 证据 SHA-256
`3e9fa5f1a54c50bdb7c4f6ed30da296b2527eaa699c7011408f7ae3236592b61`；
pandas 证据 `e51d3464a58f9819c5caa7ffefc58c661c28e8b48c8587739ce3f625c7f1f45d`。
具体路径、全部原始失败、官方 wheel/sdist pins、源码/许可证/native hash 清单在上述记录中。
新十五项加原九项来源防伪工具测试 **24 PASS**；独立进程重放一致。

**最小行为支持目标是现有 Python 边界内的 opening-hours-py + pytz 两个直接依赖**，
不需要 Ruby 运行进程或 pandas/NumPy。Mac ARM 开箱 native wheel 证明可在该资格
环境执行，不证明 Linux ARM/AMD 交付。tzdata 是独立 raw/ZoneInfo 诊断 fixture；
naive 最小组合不依赖它。编译进 wheel 的 Rust 原生组件仍是未准入的新依赖；
这不是“无新增依赖”的方案，也不因处在 Python 中就免于 native 资格。

**当前不请求批准产品接入；DECISION_NOT_READY 保持。** 仍需完整 native/传递 SBOM、
license/security、准确目标平台 artifact/profile、mirror/运维所有者、硬内存/系统调用
隔离和完整版本化 Calendar policy/input/历史与未来数据重放资格。现有平台 sandbox、
Python audit 和运行后 RSS 观测不是 native 安全或硬内存限制；相关失败保留。
三秒 wall、两秒 CPU、64 KiB 输出和固定小 fixture 的通过不能替代这些完整门禁。

如完整资格通过，可依既有授权评审并晋升精确直接/native/传递/data 依赖闭包及目标
运行 profile，记录来源、许可、安全、资源、运维责任与回退，再按 R07 和 CR001
接入受控计算适配及真实资格 issuer；不为普通技术选型重复请求批准。当前 Linux
候选 pins 不等于合格交付快照；原生 AMD、完整来源/许可/安全/运维资格尚未闭合。
精度修复证据见本文顶部；不提前更新准入状态，不猜 hash。若最终方案需要修改上游、
改变冻结架构或产品/验收范围、接受风险例外、扩大权限，或涉及 PROD、真实凭据、
预算和外发，再对该确切差异提出 CR 或取得相应操作授权。
此差异不引入第二语言运行服务、不改 Flowable 镜像/config，不扩大 A1–A3 已批准的
权限/API/schema/通知发送范围；现有独立目录仍不自动授予。评审材料须包含实际门禁
闭合证据和精确 bundle，不把普通技术选型、资格研究或合格范围内消费拆成新审批。

此结果明确取代“可能需要新增 Ruby”作为下一研究方向；旧 Biz 材料仍保留为历史
未消费证据。完成此两组有界选择即停止；下一就绪项是既有 R07 下的完整 opening/pytz
资格，不是再选第三组。产品 freeze/activation/dispatch 仍拒绝未合格配置。

独立复审 `0f85497` 后的[三项 P2 修复](S6-calendar-mature-remediation-20261008.md)明确：
公开库提供规则解析/区间，**平台适配承担本地化、截取、累计及正/逆扣减和到期边界
选择**，不是成熟库直接提供完整工作时长运算。诊断统一入口拒绝 1970 之前和 2038
起的 start/due 及跨范围遍历；此范围仅为诊断边界。符合现有语义的技术策略须记录
并验证，改变或缩减产品/验收范围才需另行明确批准。
UTC elapsed 与墙钟时长、Calendar-date holiday/跨午夜、gap/fold reject/已知 UTC start、
规则/假日/data/policy 版本与不可变 due/replay 责任必须明确。Python audit 不是 native
隔离；Linux 资格补测真实只读挂载、OOM、CPU/PID、网络、超时和输出限制，并正确
换算 RSS 单位。原 30 PASS/24 guard 证据保持原样，不冒充修复后的完整资格。

## 最小兼容方案与新增批准差异

方案保持 Flowable 的镜像、源码、默认配置及公开 REST：合格的成熟运算组件根据
不可变 Calendar 规则、假日集、IANA 数据与显式策略计算 UTC due instant，
平台绑定 exact Business/Version/node/occurrence 后交给公开 `timeDate`。
单个 `timeDate` 只执行一个已确定绝对时间；Flowable 负责该 Timer 的到期、取消和暂停。
连续工作日历计划必须另外通过合格组件逐次确定 UTC、固定不可变规则/tzdata与
source occurrence、事务 journal/Outbox、唯一身份去重和 unknown/restart 恢复，再经
既有 adapter 公开边界创建下一计划。原 `R2/PT2S` elapsed 样本不证明这条连续计划。
平台治理身份、事实、权限与有界核实，不自行计算日历或实现 scheduler。
运算组件不负责调度，不接收代码、cron、任意网络地址或真实凭据。
这是既有 R07 方向；目前尚无通过完整资格的组件。

可具体研究的其他成熟公开组件是 Zendesk Biz。
[固定版文档](https://raw.githubusercontent.com/zendesk/biz/v1.8.2/README.md)提供 schedule、
假日、shift/break、IANA zone、正/逆向业务时间 API；这些是官方能力声明，尚未实测。
[固定 1.8.2 gemspec](https://github.com/zendesk/biz/blob/v1.8.2/biz.gemspec)要求 Ruby >=2.3；
不能把 master 的 Ruby >=3.2 要求写成 1.8.2 的要求。
1.8.2 是 2019 release，维护和受支持 Ruby 运行 profile 必须另行合格。
官方 RubyGems 元数据已留存，以下是观察到的研究 artifact 身份，不是依赖准入：

| Artifact | 官方 SHA-256 | 当前边界 |
| --- | --- | --- |
| Biz 1.8.2 | `8cee37082625fcbeb2ee7746d5a3c55a024ef1395beb65cb89d75299343b4dd8` | Apache 2.0 元数据；依赖 clavius ~>1.0、tzinfo；未下载/执行 |
| clavius 1.0.4 | `a1a9973f18beafbe906f5273bdbd8bac62d6ac70c9547d43756a038326daa878` | MIT 元数据；未下载/执行 |
| tzinfo 2.0.6 | `8daf828cc77bcf7d63b0e3bdb6caa47e2272dcfaf4fbfe46f8c3a9df087a829b` | MIT 元数据；concurrent-ruby 和 timezone 数据闭包未固定/合格 |

**可能需要的新批准差异，当前不请求批准**：若冻结栈内成熟组合仍无法通过原矩阵，
才考虑合格的 **Ruby Calendar 运算组件**成为新增运行依赖。这改变 Tech Stack/
运行边界，超出原 A1–A3。已有 Python 候选失败、默认 Flowable 不完整只能说明
当前组合未合格，不能证明新增 Ruby 是必要的；Java/Flowable 公开配置与 Python
公开策略 API 尚有待限定验证的空间。Biz 1.8.2 / clavius 1.0.4 / tzinfo 2.0.6
是精确研究对象，不是已选定产品 bundle。

如日后提出该差异，最小形态是临时本地子进程（非驻留服务）：closed JSON stdin/
stdout，只计算规则/日期，不持有数据库、网络、渠道凭据；固定受支持 Ruby runtime、
TZInfo 数据源/版本/hash 与完整传递依赖，隔离目录、内存/CPU/超时/输出限制。
共享真实资源、远程服务、额外 grants、公开 API、schema/migration 不在该最小方案内。
现有 v5 / activation / journal 的批准范围不扩大；只能在合格 issuer 和现有
adapter 组合后消费结果，不能由请求自报资格。

维护成本明确新增第二运行栈的获取/缓存、ARM64+AMD64 构建与行为一致性、源码和
license/SBOM/vulnerability 跟踪、Ruby/TZInfo/data 补丁与历史 replay、故障终止、部署
包装、运维所有者及回归责任。Biz 的旧 release 与不完整依赖闭包使这些项仍 pending。
在这些材料和相同完整验收矩阵齐备前，不建议批准运行组件方向或改变冻结基线。

批准该方向不直接提升上述三个 gem，也不允许拿系统旧 Ruby 做交付。
精确受支持 Ruby artifact、全部传递依赖、timezone 数据、源码/许可证/SBOM/安全、
资源与运维所有者和完整行为证据闭合后，按已有 dependency promotion 流程接入。
未闭合项明确保留 pending，不猜 version/hash/digest，不以“批准”代替资格。
后续 Python 双组件的实际行为支持目标已在上节明确；本节 Ruby 差异仅作历史候选
说明，当前不推荐、不请求批准。现有失败候选和默认 engine 组合继续拒绝工作日历
执行。普通官方临时依赖获取与隔离验证已获授权，不拆成新审批。

不推荐给 BusinessTimeDelta 加定制规则修复或 fork：这增加未批准的上游维护责任，
且没有通过剩余矩阵。启用 Advanced Spring factory 也只能解决部分 cycle 标记，
不能据此宣称完整工作日历合格。上述选项均未应用。

## 影响、验证与回退

- Domain / UI：不改变 Business-owned Calendar、原 Task authority 或 Frozen Figma。
  未合格配置拒绝；明确 elapsed 与工作时长；无渠道发送。
- API / schema：已有 A1–A3 的 v5、activation/envelope/occurrence/intents 范围不扩大；
  正向资格签发者必须是有治理记录的真实所有者，不是 HTTP 请求自报的 flag。
- Dependency / operations：仅新增获准且合格的计算运行 profile；运算进程不持有数据库、
  网络或渠道凭据。独立 pin/cache、资源限制、超时、健康与历史 replay 必须实测。
- Compatibility：旧 v1–v4 wire/hash、旧 Instance/Deployment 不升级；历史规则和 tzdata
  保留，当前撤权/禁用仍在命令、dispatch、引擎写入和读取前检查。
- Validation：完整工作日/假日/跨午夜/shift、IANA gap/fold 显式策略、固定历史数据重放、
  非法/极端输入与终止；真实引擎重复/取消/暂停/重启；two-Business Runtime、权限、
  幂等/unknown/recovery、迁移备份恢复与生产 Web/H5 矩阵均保持必需。
- Rollback：停止新计算 admission/opt-in/worker，保留事实、规则、版本、意图和所有旧卷；
  通过原公开 engine mapping 核实未知结果。无 down/drop、隐式重试或外部补偿。

既有授权范围内，实际通过全部适用门禁并完成评审后，同步更新精确快照及相关基线/
ADR/映射记录；超出该范围的实质变更先取得对应批准。当前无契约冲突或保护路径
重叠；阻塞为真实必需资格未通过，不是等待普通技术选型的重复授权。
独立安全检查点已完成。v5/Runtime 激活、计划/可信事件、平台 occurrence、SLA/通知意图
的执行尚未实施；独立 v5 草稿 authoring 及两项 P2 修复已完成，父线程确认独立 Astra
复审 `69b0b34` 通过，见
[v5 authoring](S6-v5-plugin-authoring-20261008.md)。不以诊断的 engine Task 冒充平台闭环。
C5/S6 incomplete，S7 未启动。
