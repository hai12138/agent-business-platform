# CR-PLATFORM-SIMPLIFY-001 — 平台入口收敛、平台内账号管理与内置管理员

状态：**APPROVED 2026-11-06**（用户明确批准 A1–A4 及推进顺序）。分支 `codex/local-system-plan-20261104`。
本 CR 是用户点名的产品结构调整，独立于 L08–L11 阶段记录；不改变已有业务、版本、实例与审计事实。

## 用户原始决定（原话要点）

- 身份映射菜单拿掉；新增人员、绑定已有外部账号、企业微信/飞书账号等所有操作都在平台菜单中完成，
  接口全部拉通，不再进入 Keycloak 操作；Keycloak 只作为服务。
- 自动创建 admin，初始密码 admin123，账号密码内置、可以修改，首次登录不要求修改。
- 批准导航重组；按推荐顺序推进：入口收敛 → 首次启动与人员账号 → 模型配置统一 → 业务构建向导 →
  按业务装配智能体与业务测试 → 发布地址与渠道。

## 现状与被取代的规则

- 导航 8 个一级菜单、33 个二级入口；`FROZEN_UI_RULES.md`/`UI_BASELINE.md`“Navigation and actions”
  要求每个菜单/Tab 对应 Figma 正式稿。
- `ACCESS_CONTROL_BASELINE.md`“Approved V1 menu/admin refinement”：新部署由运维显式创建 `admin`，
  密码由部署人员输入并强制首次登录修改；A2 规定无硬编码人员/口令、无公开 bootstrap。
- 平台新增人员只创建 Platform User；登录账号需在 Keycloak 手工创建，再到“身份映射”手工绑定 subject。

## 批准的变更

**A1 入口收敛（步骤 1）。** 二级入口收敛为：
资源中心 = 知识库（检索测试、知识需求）/ 数据源（能力与契约、事件接入）/ API 接口；
测试评估 = 业务测试 / 回归测试；发布与运行 = 发布管理（发布概览、版本对比、渠道配置）/ 运行监控
（业务实例、待办审批、执行链与异常）；组织与安全 = 人员 / 组织架构 / 业务角色 / 审计；
系统设置 = 模型配置（平台模型策略）。平台角色、身份映射、身份源、资产目录、依赖影响、策略与授权
不再作为导航/Tab 入口；原路由保留可直接访问，资产目录/依赖影响仍由详情“资源引用”与全局搜索进入。
本 CR 就上述入口取代 Figma 正式稿中的对应导航；Figma 文件本身未修改。

**A2 平台内账号管理（步骤 2）。** 新增人员同时在 Keycloak 创建登录账号并建立 Identity Binding；
密码设置/重置、启停、绑定已有外部账号、企业微信/飞书身份均在人员详情中完成。平台通过专用服务账号
调用 Keycloak Admin API；运维和用户不再访问 Keycloak 控制台。身份映射页面并入人员详情。
Identity Binding 的领域语义（`(provider, issuer, subject)` → 唯一 Platform User、不按邮箱合并）不变。

**A3 内置管理员（步骤 2）。** 首次启动自动初始化内置账号 `admin`，初始密码 `admin123`，同时创建
Platform User、绑定及安装管理员权限；可在平台内修改密码；首次登录不强制修改。仅限此一个内置账号，
初始化幂等且只在未初始化时执行；“至少保留一个有效管理员”保护不变。
安全影响：新部署在修改前使用公开已知口令，安装说明须明示并建议部署后修改。

**A4 平台角色界面隐藏。** 平台角色与平台权限配置不再在界面出现；admin 自动拥有安装管理员权限。
后端授权、Casbin 判定、审计和最后管理员保护全部保留，不删除权限检查。

**A5 登录失败可诊断（2026-11-09 用户批准）。** 原因：本地证书过期时登录页只显示“企业认证校验失败”，
“重试登录”静默复用 Keycloak SSO 会话而反复失败，且无法切换账号。
- 后端：令牌核验时 Keycloak 不可达/证书无效/核验接口非 200 → `503 identity_provider_unavailable`
  （不再当作令牌无效而让会话失效）；令牌有效但没有唯一的启用中人员绑定（含人员/绑定/身份源停用）
  → `401 account_not_provisioned`；其余仍为 `401 authentication_required`。响应只含错误码，不含
  subject、issuer 或 Keycloak 返回内容。两个新错误类型继承 `AuthenticationError`，现有判定不变。
- 前端：登录回调失败按阶段给出原因分类（登录超时/会话冲突、身份服务拒绝、无法连接身份服务、
  登录凭证无效、平台无法核验身份服务、账号未开通或已停用、非人员账号、平台服务不可用）；失败后
  “重新登录”强制输入账号密码（`prompt=login`）；新增“切换账号”，走现有 Keycloak 注销回调。
- 证书到期提醒属于安装/启动自检，随 L11 安装交付实现；本次不做。
- 契约：`contracts/business-permission-policy.v1.md`、`contracts/access-control.v1.md` 错误码表同步。

**A2/A3 实施设计（2026-11-09 用户决定）。**
- 用户选择：Keycloak 管理服务账号由 Agent 用本地容器内 bootstrap 管理员一次性配置；当前已初始化的本地
  环境也创建内置 `admin`/`admin123`（保留 `local-access-admin`）；管理员新增人员时设置初始密码，
  **首次登录不强制修改**；企业微信/飞书身份绑定随步骤 6 渠道配置一起开放，步骤 2 只在人员详情预留区块。
- Keycloak 端：realm 内专用机密客户端 `platform-identity-admin`，仅服务账号，realm-management
  `manage-users`/`view-users`/`query-users`；不授 realm/client 管理权。凭据放部署私有文件
  `PLATFORM_IDENTITY_ADMIN_FILE`（0600 JSON，issuer 必须等于受信 issuer，client 不得与内省/账号标签客户端相同），
  不进仓库、不打印。
- 平台端新增账号服务（新路由，经现有授权中间件逐条映射到现有动作）：
  新增人员（Keycloak 建账号 + Platform User + 精确 subject 绑定 + 人员资料，平台侧同一事务）；
  读取账号状态；管理员重置密码（非临时）；启用/停用（平台状态为准，最后管理员保护不变，随后同步
  Keycloak）；按 Keycloak 用户名关联已有账号（解析为精确 subject 后绑定，不按邮箱/姓名匹配）。
  Keycloak 已建但平台写入未确认时不自动重试，返回明确结果，可用“关联已有账号”恢复。不新增数据表。
  密码只在内存中转交 Keycloak，不记录、不进审计正文；密码请求走凭据私有路径。
- 内置管理员：`DefaultAdminInitializer` 改为固定初始密码 `admin123`、非临时、无必需动作；
  新部署在 API 启动且安装未初始化时自动执行（幂等、分阶段记录、失败只记安全错误码）。已初始化环境
  通过运维命令创建 `admin` 人员并授予现有 `installation_super_admin` 角色。
- 普通用户自助改密暂不提供（由管理员重置）；管理员可重置自己的密码。
- 部署前提：realm 声明式用户资料须声明仅管理员可见/可改的 `platform_managed`、`platform_builtin_admin`、
  `platform_setup_id`（不必填、单值），否则 Keycloak 丢弃这些标记、账号创建在读回校验处失败。

**A6 新增人员默认全部权限（2026-11-09 用户决定：“新增后赋予所有的权限”）。**
- 平台“新增人员”（创建登录账号或关联已有账号两种方式）在同一事务内给新人员分配现有
  `installation_super_admin` 平台角色；操作者须具备平台角色分配权。关联方式改由同一个
  `POST /v1/people` 原子完成（建人员 + 资料 + 绑定 + 授权），不再由前端分步编排。
- 任务参与人/候选人关系、归属、DENY 与执行安全守卫不变：拥有全部权限的人也只能办理分配给自己或
  其候选的待办。撤销通过保留的平台角色路由完成。
- 2026-11-09 已新增的两名人员（`ac4178a6-…` 关联 `jack`，`2acc611c-…`）按本决定补授同一角色。
- 安全影响：任何被新增的人员都拥有完整管理能力，包括新增人员、改密码和停用他人（最后管理员保护除外）。

**人员目录改进（2026-11-09 用户选择）。** 列表显示姓名、登录账号、手机号、状态，按姓名/账号/手机号
搜索，每页 20 条；新增只读分页列表接口，逐行沿用现有 `read platform_user` 判定。

**集成身份（服务身份）入口调整（2026-11-09 用户选择 A）。** 服务身份是平台自动任务和外部系统调用平台时
使用的机器主体，不对应人员。人员页移除“服务身份”按钮；系统设置新增只读“集成身份”页（列表、已分配业务角色、
外部程序凭据是否绑定），无创建/启停/授权操作。底层服务身份、授权与审计不变；在第 3、4 步配置外部接入与
自动功能时改为由平台自动创建并授予最小权限。

## 兼容、验证与回退

- 旧路由与深链继续可用；已有业务/智能体/实例/发布与审计数据不迁移、不改写。
- 每步：定向单元/前端测试、类型/lint/build、加载当前本地服务、浏览器走受影响路径；新页面集中人工视觉。
- 回退：A1 恢复导航配置与页面 Tab；A2/A3 停用平台 Keycloak 管理通道即回到原手工流程，已创建账号保留。
- 更新：本文件、`docs/baseline/{README,UI_BASELINE,FROZEN_UI_RULES,ACCESS_CONTROL_BASELINE}.md` 修订段、
  导航相关测试；Figma 未更新，作为已知差异记录。

## 执行记录

- 步骤 1 入口收敛：**PASS_WITH_LIMITATIONS；2026-11-09 用户确认“导航先这样”（人工验收通过），
  提交 `aa7722c`。** `navigation.ts` 成为两级入口唯一来源，
  新增 `ui/AreaTabs.tsx` 由 AppShell 统一渲染；删除各页面自带的重复 Tab（组织与安全、资源中心、发布、
  运行、系统设置、治理页及对应 mock 页面），`ResourceTabs`/`SecurityNavigation` 移除。人员页标题改为
  “人员”，“角色与身份”卡片只保留“管理业务角色”。隐藏入口的路由保持可直接访问。业务/智能体详情 Tab 未改。
  新增 AreaTabs 9 项测试；相关 28 个测试文件 376/377 通过，唯一失败为既有 `zh-cn-regression`
  （`IntegrationWorkspace`/`SourceEgressDialog` 中 “TEST …” 文案，HEAD 已存在，未改）；
  顺带修正 `App.real-capabilities` 中 2 项与现有路由分派不符的既有断言。tsc、ESLint、build 通过。
  21 个更新、1 个新增、2 个删除文件已热加载到当前 Web（备份与 `web-sync.json` 在本机证据目录）。
- A5 登录失败可诊断：PASS，提交 `679f76a`，已加载。
- 步骤 2a 账号后端：PASS_WITH_LIMITATIONS，提交 `60e535e`。新增 `accounts/`（Keycloak 管理适配、账号服务、
  5 条路由、内置管理员运维命令）、首启钩子、契约 `platform-accounts.v1.md`；新增测试 41 项通过。本地：Keycloak
  `platform-identity-admin` 客户端（manage/view/query-users）用官方 bootstrap-admin 恢复流程创建，临时管理员已删除，
  3 次停机各约 20–30 秒；realm 用户资料新增 3 个标记属性；内置 `admin`（`8f0dc211-…`，首次运维运行创建后因属性被
  丢弃而未完成，补齐属性后接管）已绑定平台人员 `1e264e95-…` 并授予 `installation_super_admin`；
  `local-access-admin` 不变。限制：账号写操作在请求事务内调用 Keycloak，期间持有平台写锁。
- 步骤 2b 人员页面：提交 `3325c9e`，已热加载；人工视觉待确认。
- 2026-11-09 修正：新增人员时集合级 `update platform_user_profile` 判定恒为 `facts_unavailable`，
  内置 admin 新增人员被拒。改为在 Platform User 创建后按精确目标鉴权（与人员资料编辑一致）；
  内置 `installation_admin/access` 覆盖资料读写。限制：该判定在 Keycloak 账号创建之后，若被拒，
  平台侧回滚但登录账号已存在，需用“关联已有登录账号”恢复。
