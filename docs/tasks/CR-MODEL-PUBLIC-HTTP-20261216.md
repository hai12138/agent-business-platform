# CR-MODEL-PUBLIC-HTTP：公网 HTTP 模型地址在负责人确认明文风险后可保存使用（变更请求，已批准）

依据：用户 2026-12-16：“我希望识别到http本地后，可以进行保存，这个问题产生的原因是，我填写了本地模型的url地址，
但是因为是http，提示我必须填写https，或者修改部署位置为本地，但是部署位置已经自动识别为本地，但是部署位置处说明需要重新保存才会更新”。
方案（勾选风险确认后允许公网 HTTP）由 lead 在对话中说明并执行。本文只写相对路径，示例地址为文档用地址。

## 问题

- 网页端保存前校验沿用了“部署位置”仍可手选时的提示（“HTTP 地址仅限位置为‘本地’的模型”），而部署位置自 1.2.5 起由服务端按解析结果判断，
  页面已无该选项，用户无法按提示操作。
- 自建模型服务只有 HTTP、且平台只能经公网 IP 访问时，平台一律拒绝（`endpoint_http_requires_private`），改成 https 能保存但握手失败。

## 变更

- **配置字段**：`ModelConfiguration.allow_plaintext_public_http: bool`（默认 false，false 时不序列化，历史摘要不变）。
  只适用于 http 地址的通用（非 DeepSeek、非阿里百炼）模型，否则 `plaintext_public_http_not_applicable`。
  未勾选时公网数字地址直接以 `endpoint_http_requires_private` 拒绝；域名在保存时解析，公网则保存但使用批准显示同一原因。
  字段属于配置本身：修改即新修订（修订历史与原因记录），使用批准随修订重新判断。
- **服务端判断链**：`provider_boundary.model_scheme_allowed / model_destination_location`、`location_for_save / endpoint_problem`、
  `model_approvals`、`readiness.approval_protocol`、`probe_confirmation`、`OpenAICompatibleOptions` / 准入、
  `destination.resolve_destination` 与网关 `check_destination` 均带该标志：勾选后公网 http 视为 `cloud` 目的地，
  仍按批准的解析地址核验（解析变为内网、链路本地或保留地址即拒绝）。内网 / 本机 http 与所有 https 行为不变。
- **数据库（迁移 0168，含 down）**：`platform_provider_execution.source_guard()` 允许 openai-compatible 准入选项中的
  `allow_plaintext_public_http` 键（与 0157 / 0159 同样的函数改写方式）。
- **网页端**：校验提示改为按地址本身说明：无效地址为“API 地址须为有效的 http:// 或 https:// 地址…”；
  公网 http 为“公网 HTTP 地址会以明文传输 API 密钥和对话内容；请改用 HTTPS，或在模型配置里勾选‘我了解风险，仍使用 HTTP’后保存”。
  http + 公网 IP 或域名时显示黄色提示与勾选框；勾选后可保存，部署位置记为“云端”，高级设置显示“明文 HTTP（已确认风险）”。
  部署位置说明改为“平台按地址解析到的是公网还是内网自动判断，无需选择；内网或本机地址可以用 HTTP”。
  使用批准与测试就绪里 `endpoint_http_requires_private` 的文案同步。

## 已知限制

- 勾选后 API 密钥与对话内容以明文经公网传输，平台只记录负责人的确认，不能提供传输保护。
- 未在真实公网 HTTP 模型服务上实测；数据库测试使用临时 Postgres（完整迁移链含 0168 可应用、可回退、可重放）。
