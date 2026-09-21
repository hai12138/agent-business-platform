# Figma → Route → Feature / State

Source: Figma file `P3nNWP4bZcvk4AezStR52E`, read-only inventory on 2026-09-21. The document has 43 pages; formal 10–85 product groups contain **36 pages / 169 boards**. Dialogs and state variants are not separate React pages.

## Counting convention

The explicit registry in `routes.json` contains **58 route patterns / 50 distinct screen keys**, including the internal design-system gallery and global search. Aliases, scoped My Work, debug/regression and deployment/version views reuse screen keys. Browser QA visits 52 concrete URLs plus interaction states and responsive variants. This is not pixel-level certification of all 169 boards.

## Formal page mapping

Every board inherits its parent group mapping below. Exact board IDs, names, dimensions and parent IDs are in `figma-inventory.json`. Modals, validation, loading and lifecycle variants are states within these screens, not duplicated routes.

| Figma formal page | Boards | Route / feature |
| --- | ---: | --- |
| 10 工作台 | 1 | /dashboard |
| 20 业务中心 · 业务列表与概览 | 2 | /businesses; /businesses/:id |
| 21 业务中心 · 业务创建 | 4 | /businesses/new; /businesses/:id/designer |
| 22 业务中心 · 业务设计器 | 11 | /businesses/:id/designer |
| 23 业务中心 · 业务能力 | 2 | /businesses/:id/capabilities; /resources/capabilities/:id |
| 24 业务中心 · 业务版本 | 3 | /businesses/:id/versions |
| 30 Agent中心 · 列表与概览 | 3 | /agents; /agents/:id |
| 31 Agent中心 · 业务装配 | 8 | /agents/:id/builder |
| 32 Agent中心 · 模型策略 | 7 | /agents/:id/builder (Model Policy tab) |
| 40 资源中心 · 知识库 | 10 | /resources/knowledge; /resources/knowledge/:id |
| 41 资源中心 · 知识需求 | 3 | /resources/requirements |
| 42 资源中心 · 检索测试 | 3 | /resources/retrieval |
| 43 资源中心 · 数据源 | 4 | /resources/data-sources; /resources/data-sources/:id |
| 44 资源中心 · 能力与契约 | 4 | /resources/capabilities; /resources/plugins |
| 45 资源中心 · 事件接入 | 1 | /resources/events |
| 46 资源中心 · 依赖影响 | 5 | /resources/dependencies; /resources/assets |
| 50 测试评估 · 调试与用例 | 3 | /testing |
| 51 测试评估 · 回归测试 | 3 | /testing/regression |
| 60 发布与运行 · 部署管理 | 10 | /releases |
| 61 发布与运行 · 版本与回滚 | 3 | /releases/versions; /releases/channels |
| 62 发布与运行 · 渠道配置 | 4 | /releases/channels |
| 63 发布与运行 · 业务实例 | 8 | /runtime/:id |
| 64 发布与运行 · 待办审批 | 5 | /runtime/approvals; /my-work |
| 65 发布与运行 · 执行链与异常 | 1 | /runtime/traces |
| 70 组织与安全 · 用户 | 4 | /security/users; /security/users/:id |
| 71 组织与安全 · 组织架构 | 3 | /security/organizations; /security/users (import) |
| 72 组织与安全 · 平台角色 | 2 | /security/platform-roles |
| 73 组织与安全 · 业务角色 | 7 | /security/business-roles |
| 74 组织与安全 · 身份映射 | 2 | /security/identity-bindings |
| 75 组织与安全 · 审计 | 2 | /security/audit |
| 80 系统设置 · 模型配置 | 11 | /settings/models; /settings/models/:id |
| 81 系统设置 · 平台模型策略 | 2 | /settings/model-policy; /settings/policy |
| 82 登录与会话 | 4 | /login |
| 83 用户端 · 对话与我的业务 | 8 | /portal; /conversation/:agentId; /my-work |
| 84 用户端 · 移动H5 | 10 | /h5; /conversation/:agentId; /h5/instances/:id |
| 85 通用交互与异常 | 6 | /design-system; /conversation/:agentId |

## Shared states

Normal, loading/skeleton, empty/search-no-results, validation, request error/retry, disabled, missing permission, stale revision, dependency blocked, immutable published, busy/submitting, dialog open/cancel, parse failed/retry, retrieval no-results, test failed/pass, pending approval, confirmed/submitted, conversation streaming/stopped/error/retry, expired session. Each module obtains records through Service → Repository. API-only missing reads show unsupported, while Mock/Hybrid previews remain usable.

## Visual inspection and limits

Design contexts/screenshots were directly inspected for foundations, users/edit, organization import, dashboard, interview/designer, Agent assembly, knowledge, testing, deployment, models, runtime, governance, login, portal, conversation, mobile and dynamic interaction. Browser evidence is under ignored `.local/frontend-qa/`.

Representative layouts were corrected after comparison: test/deployment three-column workspaces, portal table/detail layout, two-column login, policy domains, runtime timeline, vertical BPMN, mobile widths and chat composer. Native selectors, BPMN tooling, data counts and fallback fonts remain visual differences. Brand color is the explicitly requested `#0066CC`, while some Figma boards contain `#0066FF`.

## Deep-board follow-up checklist

This checklist is intentionally not counted as complete pixel-equivalent coverage:

- Node-specific forms/execution modes and rich data-flow/field-map editors use shared Business-level editors and BPMN controls.
- Vision/reranker overrides, reindex orchestration, external-provider discovery and callback recovery require additional detailed preview states.
- CSV user import is supported; XLSX and bulk role import are not complete.
- Web/FAQ source creation, parsing/indexing/retrieval and return-for-supplement/resubmission are implemented and browser-tested. Web content is supplied to the preview adapter; no external crawler is invoked.
- Credential creation is not provided: only references are stored. No real authentication, model calls, external actions or policy decisions are simulated as authoritative.

These are frontend detail/fidelity limitations, separate from the approved Backend Contract Gaps. Ordinary missing backend APIs did not remove any formal page group from navigation.
