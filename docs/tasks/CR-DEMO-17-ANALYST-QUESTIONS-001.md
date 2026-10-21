# CR-DEMO-17-ANALYST-QUESTIONS-001 — 创建业务的结构化反问

Status: **APPROVED — implementation and deployment pending**.
Human 于 2026-10-21 在审阅方案 A 后明确回复“批准”。批准平台结构化问题和原会话单次提交，
不采用仅分页手填的方案 B；批准不等于功能、实际模型表现或视觉验收已通过。

## 原规则、原因与批准范围

`contracts/business-analyst.v1.md` 的问题结果是有界字符串列表，Human 回答进入新 Turn，
回答不是 Business Fact 或 Proposal 确认。`analyst/domain.py`、前端 `analyst-contract.ts`
尚无选项字段；`business/domain.py` 拒绝未知字段。B02 的既有三栏与自由文本补充保持。
用户需要推荐答案、自定义内容、逐题回看和整组提交；不能由前端猜测或解析散文制造选项。

批准的精确合同见 [Question set v1](../../contracts/business-analyst-questions.v1.md)：

- 保留 `kind:questions`、`questions:string[]`、Turn 顶层和原 assistant 文本投影；仅在
  provider 结果现有 response 内增加可选、版本化、有界的 `question_set`。
- 题目、顺序和字符串投影严格一致；建议答案单选，平台始终提供自定义回答，无默认代选。
- B02 左侧会话出现内嵌问题卡，允许上一题、下一题、答案汇总、返回修改和提交全部回答。
  切题保留输入，不自动发送；保留原自由文本入口，两个入口共用原发送保护。
- 答案以源 Turn、题号、实际回答组成一条原消息，不重复长题干；8000 字符限制不扩大。
  题号只是对话引用，不新增确认、授权或 Business Fact 语义。
- 同身份续期和只读重新读取保留内存答案，真实身份/会话更换清空；已接收、未知、晚响应、
  幂等及原提案确认边界继续有效。卡片提交不清空普通 composer 的未发送文字。
- 通用指引升版并兼容旧版本；只在原调用中生成选项，不增加模型请求。

`contracts/dsh-model-host.v1.md` 的 “No tools, retries or model fallback” 保持，ADR 0002
的 DSH Gateway 边界保持。不启用原生 ask_user_question、挂起续接或新浏览器流协议。
不改 Figma 文件、路由、权限、依赖、账号、秘密、DSH Core 或其它 Agent 会话。

## 兼容、持久化与回退

缺省新字段不序列化，旧 context/result canonical 字节及哈希不变；新结构受完整回执核验。
`0063_analyst_provider_receipts.up.sql` 保留原问题投影、历史文本和顶层变更守卫。
新结构拟复用现有 JSON 持久化，但必须通过一次性 PostgreSQL 完整事务、守卫与重启读回。
**不授权迁移或 SQL 守卫修改**；若现有持久化不接纳，停止另列精确变更。

先建立新旧问题和新旧指引的双读兼容制品，再启用新指引/schema 生成。
新指引 context 即使尚在 generating 或最终返回 interview，也可能无法由旧后端读取。
首次保存新指引或 question_set 前须验证兼容回退制品；此后回退只选该兼容制品，
同时关闭新指引和新结构生成，保留历史、回执及业务事实，不退回不兼容旧解析器。

## 验证、执行与停止

执行顺序及预算见 [DEMO-17](DEMO-17-ANALYST-QUESTIONS-20261021.md)。覆盖严格解码、
旧哈希不变、新回执绑定、长题组/Unicode、一次提交、失效恢复、未知及换号隔离，
以及真实组件的隔离浏览器键盘、焦点、滚动和截图。原测试断言与完整闸门保留。
PG 测试跳过不能计为通过；无实际模型调用不得声称真实推荐质量已验证。

沿用既有验证后最小本地部署授权，先准备精确制品、在途检查、兼容回退与健康核验。
本批准不新增真实模型调用预算、生产操作或无保存输入的页面刷新授权。
原 gate 的 NEEDS_DECISION 仍须停止独立审查，不自行 --confirm；前卡未合入不开始后卡。
批准范围到本功能为止，不顺延其它发布任务。新增存储、迁移、依赖、权限或工具生命周期需另批。
