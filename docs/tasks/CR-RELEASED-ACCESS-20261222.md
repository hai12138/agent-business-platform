# CR-RELEASED-ACCESS：发布后由访问对象决定谁能使用（变更请求，已批准）

依据：用户 2026-12-22 在线上实测后选择“改规则”。采购业务智能体已发布（TEST 发布：web/h5/wechat 渠道绑定到有效部署），
配置修订 3 的访问对象为 25 人（按人员 / 部门），但测试人员只有创建人，其他同事的“我的智能体”为空。本文只写相对路径。

## 问题

`apps/api/agent_platform_api/agent/entry.py` 的 `AgentEntryService._context` 在“测试”和“运行”两种模式下都要求
`subject.id in policy.test_audience_user_ids`，发布之后测试人员名单实际成了正式用户名单。

## 已定规则

配置一旦是某个渠道上有效发布绑定所服务的那一份，谁能使用由“访问选择器（人员 / 部门 / 旧版角色）+ 渠道自己的可选人员范围”决定；
测试人员只限制发布前的测试。未发布的配置（只启用了测试入口，没有有效绑定服务它）仍要求测试人员，与现在一致。
对话测试（`candidate_test`）模式不变。

## 方案

1. 端口 `NewEntryAdmission` 增加 `serves(configuration, channel_kind, subject) -> bool`，由 `ReleaseService.serves` 实现
   （`release_governance/service.py`，在一个事务内，任何查找失败都返回 False，不抛拒绝）。仅当全部成立才为 True：
   该渠道有绑定；不是访客渠道且当前没有访客授权；渠道启用且有部署；渠道人员范围为空或包含此人；部署有效且与渠道的
   智能体、环境一致；部署候选版本的来源配置（编号、修订、摘要）与被请求的配置完全相同。不重复完整的就绪检查
   （路由与创建对话仍会执行 `require_new_entry` 的完整检查）。
2. `_context`：测试模式仍要求测试人员；运行模式要求测试人员，除非 `new_admission.serves(...)` 为真。先判断是否在测试人员里
   （便宜路径），不在才调用 `serves`。其余条件、租户检查与访问选择器检查对所有人照旧生效。
3. `binding_ready` 的“渠道人员范围不得超出测试人员”（`release_audience_widening`）检查不变。
4. 前端文案（`RealAgentRuntimeTest.tsx`）：说明发布前后的区别。

## 不变的保证

对话测试模式；未发布配置的测试人员限制；租户检查；访问选择器；渠道人员范围；访客路径；绑定必须服务同一修订与摘要。

## 测试

- `tests/test_agent_entry_authority.py`（真实 PostgreSQL）：运行模式下，访问对象内但不在测试人员里的人——无发布绑定被拒；
  有服务该配置的绑定被允许（修改前此用例失败）；绑定不服务时被拒；测试模式即使有绑定也被拒；测试人员成员不会触发发布查询；
  访问选择器不匹配时即使有绑定也被拒。
- `tests/test_release_governance.py`：`ReleaseService.serves` 的各条件（无绑定、精确配置、较旧修订/摘要/其他配置、渠道未绑定、
  渠道人员范围排除、渠道停用、部署暂停、访客渠道、部署缺失）。
- “我的智能体”（`ReleasedConversationService.my_agents`）经 `require_entry` → `_context` 判断，没有端到端的 PostgreSQL 夹具，
  由上面两组用例分别覆盖。
- 前端：文案断言（`PreReleaseChecklist.test.ts`）。

## 补充：网页 / H5 的会话列表不含微信会话

- 现象：用户绑定微信后，已发布的网页（`PublishedAgentPage`）会话列表整体失败，提示“会话回执无效”。
- 原因：页面请求 `GET /v1/conversations?mode=runtime&order=newest&agent_id=…`，服务端同时返回该用户同一智能体在微信渠道
  （`channel: "wechat"`）的运行会话；前端 `decodeConversation` 只接受 web / h5，遇到 wechat 行就抛出，整页列表失败。
  `list()`、`listAll()` 有同样的隐患。
- 决定：网页 / H5 只显示 web / h5 会话，微信会话留在微信里。单个会话的读取（`get` 等）仍拒绝非 web / h5。
- 修复：`GET /v1/conversations` 增加可重复的查询参数 `channel`（web / h5 / wechat），在 SQL 的 LIMIT/OFFSET 之前过滤；
  `list_owned` 校验取值（否则 `invalid_conversation_page`）。前端 `listPage` 请求 `channel=web&channel=h5`，`listPage`/`list`/`listAll`
  对服务端仍返回的其他渠道运行会话行直接跳过，真正格式错误的行仍然报错。
- 测试：`tests/test_conversation_service.py`（真实 PostgreSQL：渠道过滤、分页偏移、非法渠道）、`tests/test_conversation_http.py`
  （`channel` 参数透传与非法值 422）、前端 `data/conversation-runtime.test.ts`。
