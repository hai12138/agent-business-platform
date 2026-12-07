# 知识库流程简化（设计，2026-12-07，用户已同意方向）

依据：用户要求“1. 创建知识库 2. 上传文档 3. 智能体装配使用”，现有流程（处理版本、预算 / 上限授权、手动处理、原文报告、手动发布、在线处理路径）冗余；`CR-KNOWLEDGE-LIVE-LIMITS-20261207.md` 取消调用上限。

## 目标流程
1. 新建知识库：名称、说明；向量 / 重排模型默认取“系统设置”的默认模型，可改。
2. 上传文档 / 添加常见问题：平台在后台自动解析、建索引；每个文档显示 处理中 / 可用 / 处理失败（原因），失败可重试；处理成功自动生效。
3. 智能体装配：选择知识库；智能体始终使用该知识库当前可用的全部文档，新文档处理完即可被检索，无需重新装配。
4. 检索测试：保留为可选辅助功能。

## 去掉
- 处理版本选择：平台按知识库当前模型配置自动确定（配置变更时自动重建）。
- 预算 / 调用上限授权（含在线路径的运维上限）。
- 原文验证报告与手动发布：处理完成即自动生效（内部仍保留原文核对与发布记录，仅不再要求人工操作）。
- 在线处理路径（live-v2）入口：页面不再使用。

## 保留
- 知识库访问权限、租户隔离、审计记录；每个文档的处理结果与原文引用（回答注明出处）；处理与生效记录（内部自动生成，可追溯）。

## 迁移
- 现有“平台测试知识库”：已处理并发布的修订 2 继续可用，转入新流程。
- 已装配知识库的智能体：改为跟随知识库当前可用内容（不再固定某次发布）。

## 实施（分步，每步测试通过后提交）
1. 后端：上传 / 来源变更后自动排队处理（自动确定处理版本，不要求预算）；处理成功自动发布；处理失败记录原因并支持重试；取消预算 / 上限检查。
2. 后端：智能体知识检索跟随知识库当前生效内容。
3. 前端：知识库页简化为“文档列表 + 状态 + 重试 + 删除 + 检索测试”；新建知识库默认模型；去掉处理版本、预算、报告、发布、在线路径卡片。
4. 实测：新建知识库 → 上传文档 → 自动可用 → 智能体装配并在对话中检索命中。

## 风险
- 无人工审核：处理成功即被智能体使用，错误文档需删除或替换纠正（用户已知悉）。

## 用户确认（2026-12-07）与第 1 步实施方案
- 用户确认按本设计实施。
- 已核实的现有接口（普通路径，`/v1/knowledge-assets/{id}/...`）：
  - 处理版本：`POST configuration/generations`（`ConfigurationService.capture`，body `CaptureConfiguredGeneration`）；新建时状态 `blocked`，处理命令开始后推进。
  - 处理命令：`POST execution/commands`（`ExecutionService.start`，body `StartKnowledgeCommand`：`generation_id`、`kind=process`、可不带 `budget_id`，平台自动分配预算）；`GET execution/commands/{id}` 读状态（queued → completed / failed）。
  - 发布：`GET execution/reports/{command}`（`Publications.report(... publish=False, read_only=True)`）→ `POST execution/publications`（`PublishKnowledge`：`command_id`、`report_digest`、`expected_revision`、`decisions=[]`）。
  - 检索：`POST execution/commands`（`kind=retrieve`、`query`、`publication_id`、`limit`）。
  - 运行环境已用以上接口完成“平台测试知识库”修订 2 的处理、发布与检索。
- 实施方案：新增“自动处理”编排（后端），上传 / 来源变更提交成功后以上传人身份排队：取默认模型配置 capture 处理版本 → start process（不带预算）→ 工作进程轮询完成后自动 report + publish；失败记录原因、可重试；同一知识库同时只有一个自动处理。前端上传后显示状态，不再展示处理版本 / 预算 / 报告 / 发布卡片。
- 补充（已核实）：可用处理配置由 `GET /v1/knowledge-assets/{id}/configuration/options` 返回（`configurations[].reference{id,revision}`），自动处理取与知识库向量模型一致的那一项（唯一时直接取）。
- 具体实现：
  - 新表 `platform_content.auto_process`（迁移）：`asset_id`、`source_revision`、`actor_id`、`generation_id`、`command_id`、`publication_id`、`state`（queued / processing / published / failed）、`error_code`、`attempts`、时间；同一知识库同一来源修订一条。
  - 接口 `POST /v1/knowledge-assets/{id}/auto-process`（上传 / 添加常见问题成功后由页面调用，也可手动重试）：以当前人员身份 options → capture → start process（不带预算），记录队列行。
  - 工作进程循环：处理命令完成后以记录的人员身份 report → publish（`decisions=[]`），失败写原因；发布成功后状态为 published。
  - 前端：上传后调用自动处理；文档列表显示 处理中 / 可用 / 处理失败（原因）+ 重试；去掉处理版本 / 预算 / 报告 / 发布 / 在线路径卡片。

## 实施进度（第 1 步，进行中）
- 已提交：`content/autopilot.py`（`KnowledgeAutopilot.request / tick / latest`）与迁移 0142（`platform_content.auto_process`，已加入清单，尚未部署）。
- 待做：
  1. 装配：在 `content/execution_runtime.py` 创建 `knowledge_execution_publications` 之后，`state.knowledge_autopilot = KnowledgeAutopilot(<平台库 DSN>, state.configured_generation_service, service, publications)`；启动事件中起一个每 5 秒调用 `tick()` 的后台任务（关闭时停止），`tick` 在独立线程执行（不在请求事务内）。
  2. 路由：`POST /v1/knowledge-assets/{id}/auto-process`（以当前人员 `request`）、`GET /v1/knowledge-assets/{id}/auto-process`（`latest`）；在 `authorization/http.py` 映射并补分类测试。
  3. 测试：替身服务（形状与真实服务一致）覆盖 request 幂等、无配置失败、完成后自动发布、失败记录原因；迁移上下行。
  4. 前端：上传 / 添加常见问题成功后调用自动处理；文档列表显示状态与重试；移除处理版本 / 预算 / 报告 / 发布 / 在线路径卡片。
  5. 部署（迁移 0142）并实测：新建知识库 → 上传 → 自动可用 → 智能体装配检索命中。

## 实施结果（2026-12-07）
- 提交：`c9e8a4c` / `708a278` / `ba49b47`（自动处理编排、后台循环、路由与权限映射，迁移 0142）、`721f733`（测试）、`d51f6f2` / `4cb7305` / `193df38`（知识库页简化与状态）、`99d10f2`（装配的知识库跟随最新已发布修订）、`6fe8dfb`（装配页说明）。
- 自动测试：后端知识相关 8 组测试（含自动处理、跟随最新修订）通过；前端 378 个文件 / 5244 项测试、类型检查、代码检查、构建通过。
- 运行环境实测：
  - “平台测试知识库”添加常见问题“设备保养常见问题”后，无需任何手动操作，来源修订 3 自动处理并生效，页面两份文档均显示“可用”。
  - “设备问数助手”装配页“选择知识库”按名称选择“平台测试知识库”，冻结修订 5、配置测试入口后，多轮对话“请根据知识库回答：空调多久保养一次？”回答引用《设备保养常见问题.txt》原文（每三个月保养一次……服务器机房空调每月巡检）。
- 限制：
  - “装配后新增文档也能被检索”在运行环境未单独实测（装配时最新已是修订 3）；由单元测试覆盖。
  - 在线处理路径（live-v2）及其上限 / 模型绑定未改动，页面已不再使用。
  - 检索测试页仍沿用原有面板（可选辅助功能）。
