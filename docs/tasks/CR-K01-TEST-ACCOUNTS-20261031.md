# CR-K01-TEST-ACCOUNTS-001 — 三个专用非管理员 TEST 身份

STATUS: APPROVED (2026-10-31) — Human: “批准创建，测试后保留供复验”。
按本文精确创建/绑定/最小授权清单执行；测试后保留本次新账号和相应测试授权供复验，
不执行原建议的自动停用/撤销。密码设置仍由 Human 接管。2026-11-02 三个 Keycloak 账号已创建并立即禁用；
对应三个 Platform Human 和精确身份绑定已创建并读回；尚未设置新密码或授权。
精确 ID 和正常页面回执见当前执行记录。
BRANCH: `codex/workorder-publish-20261031`。

Human 已明确没有可用非管理员账号；不再询问现有账号，也不接管数据库中两名既有用户。
本补充请求把 [已批准 CLOSE-3 A–D](CR-K01-CLOSE3-ACCEPTANCE-20261031.md) 的三主体前置条件变为
可审阅的最小创建方案。本补充的独立批准现已覆盖本次账号创建和列明的两个新增 Platform Role。
保持 localhost；DSH 受影响套件按 Human 指示暂停。五个修复页面的 Human 视觉通过单独记录，
不把它扩大为新账号已登录、跨人办理已通过或 K01 已关闭。

## 精确对象与身份边界

只使用现有 `local_acceptance_manual`：Keycloak `https://localhost:19445`，realm
`local-acceptance-manual`，client `local-acceptance-web`，Web `https://localhost:19443`、
API `https://localhost:19444`。不重建 realm/client/provider，不启用自助注册、不改变密码策略、
TLS、代理或登录流程；不使用初始化器、默认管理员引导、SQL INSERT/grant 或模拟 bearer。

申请恰好以下三名测试 Human；名称只说明本次验收职责，不代表现实个人：

| 标识 / 拟 Keycloak username | 测试职责 | Platform/Business 权限 |
| --- | --- | --- |
| 甲 `test-workorder-applicant-20261031` | 提交本人新报修及查询本人范围 | 仅现有申请人角色和精确新版本运行/必需读权 |
| 乙 `test-workorder-handler-20261031` | 同一工单调度、处理 | 仅现有部门主管和设备管理员角色及精确新版本运行/必需读权 |
| 丙 `test-workorder-denied-20261031` | 独立未授权负例 | 只建立可登录 Human；不赋本业务角色、能力、实例/任务、知识、管理或模型凭据权限 |

在 Keycloak Users 中按 exact username 预查，名称碰撞即停止该账号，不自动复用、覆盖或改名。
每个新 Keycloak User ID、Platform User ID、Identity Binding ID 均由正式服务产生并读回；
三个主体必须互不相同，也不能等于当前管理员。身份绑定使用受信 Keycloak 记录的 `sub`，
不能把 username 当 sub；issuer 固定为 `https://localhost:19445/realms/local-acceptance-manual`。
不填写邮箱、手机、真名或其他不必要的个人资料，不发送邀请邮件。

三人不授 Keycloak realm-management/client admin 角色、组继承管理员或平台 installation_admin；
创建前核对 realm default role 的有效管理权，若默认继承含管理权，停止，不能修改全 realm 来凑本测试。
平台不自动分配组织、其他业务角色或任何历史角色。普通用户只在完成绑定和当前状态核对后启用。

## 正常管理路径及密码接管

创建使用现有 Keycloak Admin Console 的 Users 路径或同一已认证管理操作的公开 Admin REST
`POST /admin/realms/local-acceptance-manual/users`；仅创建新用户元数据，最初 disabled、无 credentials。
[Keycloak 26.7.4 Admin REST](https://www.keycloak.org/docs-api/26.7.4/rest-api/index.html) 提供用户创建、
读取、生命周期管理。当前平台源码的 `identity/api.py` 提供下述正式接口：

1. 当前管理操作者在 Keycloak 正常登录；若没有管理会话，由 Human 自行登录，Agent 不读取管理凭据。
2. 创建三个无密码测试账号、读回各自 ID。平台安全管理的“创建平台用户”执行
   `POST /v1/platform-users`，随后在“绑定身份”执行
   `POST /v1/platform-users/{id}/identity-bindings`，body 仅为已核实的 issuer/sub。
3. 用 `GET /v1/platform-users/{id}/identity-bindings` 与受信 Keycloak User ID 对照；唯一、enabled
   provider、Human 类型必须成立。生命周期用现有 `PATCH /v1/platform-users/{id}`，不新增 HTTP 路由。
4. 到每个新账号的 Credentials/密码设置步骤时由 **Human 接管**，自行输入符合现有策略的密码；
   Agent 不生成、读取、记录、复制、代填密码，不调用 reset-password 接口，不记录截图中的凭据。
   三名测试身份可由 Human 控制，但三个正常登录会话必须分别证实；不要求三名现实参与者。
5. Human 完成密码设置后启用对应 Keycloak 用户并正常登录 Web；Agent 只核对
   `/v1/access/session` 的 subject_id/kind 和受控绑定，不读取 token/cookie。登录失败保持阻断，
   不模拟身份、不篡改前端 session、不重置其他用户密码。

创建与绑定的 201 回执丢失时先按 exact username/已有 ID 做只读核实；没有确定结果不重复创建。
若平台已创建但后续绑定失败，保留其 disabled 状态及部分回执；不删除已有身份或冒认成功。

## 最小角色和权限清单

2026-11-02 获批 [R/U/N 补充](CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-20261102.md) 取代下表旧业务角色对象。
本轮改用三个专用空角色，精确 ID 见执行记录；下面动作/资源/主体边界保持，旧角色不再追加成员或规则。
U/N 的有限页面实现亦由该补充批准，原排除新产品代码的约束仅在这一范围被取代。

同一业务 `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`，同一 Agent
`14f13701-c336-4728-a5a6-ced0bbbd9d1d`。新策略引用仍需同一业务后继冻结版本 Vnext；
其 ID 必须读回后写入规则。旧修订 14、旧实例、发布和授权保持。
2026-10-31 只读比对原冻结 snapshot 得到现有三个 active 业务角色：

| 角色 | 精确 ID | 新 assignment |
| --- | --- | --- |
| 申请人（虚构） | `9c8cc796-e8ed-489a-ae70-b03aa2f759b5` | 仅甲 |
| 部门主管（虚构） | `c77c3c9b-4f0b-46b2-9592-e000273da278` | 仅乙 |
| 设备管理员（虚构） | `b7e71cb4-1f89-476e-9326-19feb1bb553f` | 仅乙 |

这保留“两名办理人、三种职责”的准确说法；不宣称调度和处理是第三名办理人。丙不分配以上角色。
角色追加用 `POST /v1/business-roles/{role_id}/assignments`，只提交读回的用户 ID；不撤销原成员。

运行规则经安全管理的 `GET/PUT /v1/access/role-policies/business/{role_id}` 追加到完整现有快照，
带当前 `expected_version`；冲突先重读人工审阅，不盲重放覆盖。所有新行均为 TEST、此 Business、
Vnext；保留原角色所有已有规则及 hash 证据。最小集合如下，能力 UUID 沿用 CLOSE-3 C 的七项表：

| 角色 | 新版本独立能力 grant | 必需 Runtime/S3 grant |
| --- | --- | --- |
| 申请人 | `business_capability/action` 仅发起报修 `8a1468d1-0433-4717-8973-693a06b14758`、提交申请 `79b0346e-15ea-4b94-a3d7-49ae9f0e4a76`；query 仅 `8b378768-e488-40cb-87ac-ddbcf29ff28e` | `business_resource/execute`（受限此业务/Vnext）；`business_resource/read` self_owned；`human_task/read,submit` self_owned |
| 部门主管 | action 仅调度认领 `84366d36-2848-4d08-bbd1-12ab4c2b260c`、调度提交 `d73dbc6c-90f4-40f9-8d9d-db201e379492` | `human_task/read,claim`（受限此业务/Vnext，并经当前候选资格与 node 守卫）；认领后 submit 为 self_owned |
| 设备管理员 | action 仅处理认领 `bb397811-d3ff-41a6-af94-88d40698886f`、处理完成 `a90dfded-40b7-4f33-aaae-234d78af116a` | `human_task/read,claim`（同上）；认领后 complete 为 self_owned |

claim 前任务尚无唯一 owner，不能把候选 claim 伪写为 self_owned；若目录只能表达 Business/Version
内 all，授权仍只限这两个精确边界，并保留候选/节点/关系校验。不能授跨 Business/Version 的 all。
先核对任务交互 API 的实例字段读取要求；确需额外 `business_resource/read` 才能办理时，必须给出
具体已创建实例 ID 后授权 explicit_resources，仅这张新测试单，不授乙读取全部旧工单。
角色分配不等于 grant；能力规则、S3 权限、当前候选/参与人、冻结 policy 必须同时成立。

申请额外创建两个专用 Platform Role，以免改变当前共享管理角色的其他成员：

- `k01-workorder-policy-manager-20261031`：只给当前管理操作者 M
  `fc3ba580-daed-46bb-aa23-47da8d49af98`；仅 `business_policy_management/read,create,update,disable,enable`，
  TEST，explicit_resources 为此 Business。角色默认无其他规则，不赋给甲乙丙。
- `k01-workorder-source-reader-20261031`：只给甲乙；仅 `knowledge_asset/read` 对
  `2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89`、其发布修订 2 经正式元数据读回的源 File 的 `file/read`，
  以及此 Agent 的 `agent_definition/read`（若入口按自身合同需要）。全部 exact resource IDs/TEST；
  不授知识发布/处理/retrieve、Agent 管理/测试/发布、model_registry/model_credential 或其他平台权。
  若实际 source 集合与原一片段资料不符，停在授权前，不扩大到任意文件。

新 Platform Role 由 `POST /v1/platform-roles` 创建，写规则使用公开 policy API，assignment 使用
`POST /v1/platform-roles/{role_id}/assignments`。M 执行这些安全管理操作的当前权先单独验证；
不足则停在具体动作，不启动默认管理员引导或给新测试账号临时管理员。
原 A–D 已授权的新版本定义/冻结/发布管理动作继续由 M 完成，不转授甲乙。

## 验证顺序、不可代替项与保留

1. 三个新账号先完成真实登录和唯一 Human 绑定，记录无 installation_admin、无 Keycloak 管理继承。
   在运行 grant 前，甲乙丙均拒绝该业务写入；不得把未登录 401 当已登录无权 403。
2. 审核并追加上述角色/精确 Vnext 规则。甲 start/submit；乙真实 claim、调度 submit、claim、complete；
   回执逐一证明 actor IDs、当前 role/policy、单次效果。甲 query 只见本人允许行。
3. 丙持续无业务 grant，访问发起、他人任务/实例均无 effect/无泄漏；错角色甲不能 claim 乙任务；
   当前权被撤销后迟到回执/重复确认不复用。所有已有其他用户/角色/业务行保留。
4. 同一 Agent 后继版本 entry config 的 audience 必须显式引用甲乙；配置本身不授业务/知识/模型权。
   丙不属于 audience 的拒绝只能证明入口策略，不可代替其已登录后的业务 API 授权负例。
5. **真实模型限制仍存在**：当前 model credential 只允许 owner 使用；不把 M 的凭据复制给甲乙，
   不冒充 M、不调整模型 owner。K01 的普通 API/任务消费可独立验证；多用户真实 Agent 对话若需要
   新模型执行委托，应另列具体合同/安全 CR，不能靠本账号提案放宽。DSH 暂停也不以创建账号绕过。
6. 保存每个新增用户/绑定/assignment/grant 的实际 ID、actor/trace、前后 policy_version 和非敏感
   回执；不保存密码或会话凭据。按 Human 已批准的选择，测试后保留本次新账号、assignment 和
   测试授权供复验，不自动停用或撤销；保留全部审计与业务历史，不删除账号/实例。已有用户和共享规则不清理。

已批准执行：创建上述三个无密码非管理员 TEST 账号及各自 Platform Human/唯一身份绑定；列明的
现有业务角色 assignment、两个专用 Platform Role 与精确新版本最小规则均在批准范围。密码由
Human 在正常 Keycloak 页面接管设置和登录；不再索取现成账号。Human 明确选择测试后保留账号
及本次测试授权供复验；不执行原建议的自动停用或撤销，保留全部审计。

本 CR 不批准数据库/realm 重建、任何真实密钥读取、模拟身份、跨用户模型授权、DSH 地址例外、
新产品代码、PROD 或旧 S 重试。本补充已批准，但当前 master 管理登录尚待恢复；任何未知回执、主体歧义、授权超出清单、
安全配置差异均停止相应动作，不以创建成功声称多人员闭环完成。


## Console creation sequencing supplement — 2026-11-01 (APPROVED)

The current normal Admin Console has no enabled/disabled input when creating a user.
The exact official 26.7.4 [CreateUser source](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/js/apps/admin-ui/src/user/CreateUser.tsx)
sets `enabled: true` in the create request. The approved initial-disabled order therefore
cannot be performed through this visible form. No account has been created by this discovery.
The manual realm default roles, including inherited roles, were read normally: only the default
composite, offline_access, uma_authorization and account self-management/profile roles were
present; no realm-management/client administrator role. The default-group list is empty.
The full current user list and a `test-workorder-` prefix search show no proposed-name collision.

Human approved this exact adjustment with “批准这个顺序调整”. After verifying the recovered original administrator,
create each of the same three exact usernames through the normal console with no credentials,
required actions, email, personal names or groups; immediately disable that exact returned user
through its Details switch and verify disabled before creating the next. Stop on an unknown
create/disable outcome and read the exact username/ID rather than resend. No password, identity
binding, platform assignment or login is performed during the enabled-without-credential interval.
Then continue the already-approved disabled binding and Human password/login sequence unchanged.
No default role, realm policy, authentication flow or existing account changes are proposed.

The explicit sequencing decision supersedes only the initial-disabled ordering. The alternative
remains a Human-operated public Admin REST create with `enabled:false`;
agent tools will not extract the administrator's bearer token or credentials to do it.
