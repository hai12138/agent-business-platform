# CR-K01 — 既有 Human 身份页的人工核验绑定入口

STATUS: APPROVED 2026-11-01 — Human：“批准该人工核验入口及同路径验证”。实现及实际验收结果另记。
OWNER: [设备报修扩展验证](WORKORDER-EXTENDED-QUALIFICATION-20261031.md)。

## 具体断点与冻结边界

[已批准三账号方案](CR-K01-TEST-ACCOUNTS-20261031.md) 要求正常创建平台 Human，并用受信
Keycloak 页面读回的 sub 绑定既有 provider。后端 POST/GET、DTO、独立权限和唯一性检查
均已存在；真实 `RealSecurityDirectories` 页面只有绑定读取，没有提交入口。

正式 O11（Figma 101:712、FIGMA_IMPLEMENTATION_MAP:322）要求可信外部身份候选及明确
“确认绑定到平台用户”；F9-CONFORMANCE-AUDIT:2895–2906 曾明确拒绝泛化 binding CRUD。
当前 API 不提供机器核验候选流，Mock 的 verified 标记不能用在真实服务。账号 CR 又明确
不批准新产品代码，因此不能把手填身份表单默认为已获批准的接线修复。

请求一个窄 UI 例外：在现有 Human 身份映射上下文接通“人工核对后绑定”的明确操作，使用
既有正式 POST；明确是管理操作者的人工核验，不声称完成了机器可信候选验证。无需新增
公开 API、字段、权限、schema 或导航。也可继续由 Human 自行调用已批准公开 API；Agent
不会读取管理员 bearer 或凭据来代替正常登录。

## 最小实现

1. 仅在既有 Human 映射上下文，选择已可读且启用的 Human 与已注册启用的 provider。
   provider ID/issuer 只读，输入从正常身份管理页面核实的精确 subject；不从姓名、手机号、
   username 或账号标签推导。显示完整目标和身份元组，经独立确认后才提交一次。
2. 只调用 `/v1/platform-users/{id}/identity-bindings`，body 仅 `{issuer,subject}`。
   后端当前授权、Human 类型、provider 状态、唯一性和特权绑定保护保持原样。响应必须与
   原选定用户/provider/subject 对应；不增加角色、创建 provider、Service Identity、force
   merge、解绑、API 控制台、密码或 token 输入，不写死本次知识或账号 ID。
3. 页面明确标注“由操作者核对外部账号”；不制造 enterprise_verified 或机器验证回执。
   用户/身份变化清除旧结果并忽略迟到回执；同一 Human 的正常续期保留普通未提交输入。
4. 双击只发一次。回执未知时保留原元组和锁，关闭重开仍只能 GET 核实；唯一精确匹配只显示
   “已核实匹配绑定”，不声称原 POST 成功。空、过滤、403/404 或读失败都不能解除重发锁。
   冲突保持隔离，不覆盖已有绑定。

候选改动限于 `security-directory.ts`、`RealSecurityDirectories.tsx` 或一个专用子组件/控制器，
以及对应测试。保留 provider 目录只读页面，不挂未支持的 ApiOperations。批准后同步更新
UI 规则中的这处人工核验例外，不改 Figma 文件或原 O11 机器候选功能的未实现事实。

## 验证、兼容和停止

验证精确 route/body/response、禁用/错误类型/provider 状态、权限拒绝、单次提交、未知后
仅 GET、身份更换、同人续期与冲突不覆盖；运行受影响单测、lint/typecheck/build。浏览器
复验同一路径的成功/未知/拒绝、键盘和窄屏状态，另请 Human 确认新页面视觉。随后沿已
批准的三账号方案，在正常登录会话下完成真实绑定。无身份或授权创建由本 CR 自动执行。

既有绑定、业务、Agent、权限和数据保持；回退只撤回新增 Web 入口，已经正式创建的绑定
不删除。未知写保持未知。原管理员独立登录及三个账号密码仍按已批准方案由 Human 接管。
此批准不改账号方案范围、不批准数据库补迁移、跨人模型授权、PROD 或旧 S 重试。
