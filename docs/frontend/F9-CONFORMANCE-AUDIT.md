# F9 — Frozen Product Spec + Figma Conformance Audit

Post-audit corrections and current verification are recorded in [F9 correction progress](F9-CORRECTION-PROGRESS.md). This file preserves the original live-source findings and decision evidence; pre-correction statuses below are historical, not a claim that the later code remains unchanged.

Date: 2026-09-22

## Outcome and scope

- **F9 acceptance STATUS: FAIL — corrections and browser acceptance pending.** This is an audit baseline, not a full-conformance certificate.
- F9-01 source/code audit: all 36 formal groups / 169 boards covered; implementation gate may open after this checkpoint.
- Priority: frozen product rules > formal Figma > implementation. Starting HEAD: f75c3df806f8724ce43cbb14abe98b28196657e8.
- Branch: codex/frontend-f9-conformance-correction. No push; no Backend/schema/migration/API/dependency/Figma changes.
- Existing docs/PROJECT_STATUS.md, Phase 3 task docs and spikes/** changes remain protected.

## Resolved decision F9-BLOCK-01

The product owner approved the proposed narrow resolution by replying “同意”: replace D01's undefined Business percentage bars with frozen fact/readiness states, retain the surrounding formal layout, and do not modify Figma. Statuses must follow actual confirmation/dependency facts; percentages must not be converted into invented statuses. This approval does not authorize resolving future material conflicts independently. The earlier evidence below is retained as the decision record.

The live formal D01 dashboard contains percentage progress for Business definitions, while the frozen product rules forbid fake Business completeness percentages. The formal shared guidance also explicitly requires retaining the original dashboard. The implementation must not decide how to reconcile these instructions.

### Live evidence

| Source | Verified evidence |
| --- | --- |
| [Formal page 10 工作台, 268:1158](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=268-1158) | Its reading note states that this Page is the design/development baseline, retaining board numbering and visuals. It is not an archive or snapshot. |
| [D01 工作台, 9:2](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-2) | Live Design Context, metadata, screenshot and native annotations were retrieved. The annotation calls this a fixed example with limited interactions, not a live backend. |
| [业务进展, 17:178](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=17-178) | Procurement: 82%, status 进行中; repair: 64%, status 开发中; contract approval: 91%, status 测试中. Rows also contain role, dataset and linked-Agent counts. Percentage text nodes are 17:196, 17:211 and 17:226. |
| [H01 阅读方式与冻结边界, 192:7](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=192-7) | “工作台保留原版”; formal menu-page originals are the development baseline; conflicts must be registered and confirmed, not guessed by the coding model. |
| [H04 业务建模与执行规则, 192:10](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=192-10) | Fact-based modeling states and Design/Test/Production readiness; no fake AI completeness percentage. |
| F9 request §5.3, §20 | Prohibits fake Business completeness percentages and requires stopping on a material formal-design/frozen-rule conflict. |

The inspected D01 design context and annotations do not supply a numerator, denominator or operational metric definition for these percentages. This audit does **not** invent one. It also does not assert that every percentage anywhere in the product is forbidden: measured runtime metrics are a separate question.

### Approved decision, implementation pending

Recommended narrow resolution: explicitly approve replacing only D01's three Business percentage bars with the already-frozen fact/readiness states, retaining the surrounding formal layout and recording the approved deviation. No Figma write is authorized or performed by this proposal. Do not fabricate how the three example businesses map to readiness states; use evidence-backed fixture facts under the approved semantics.

Alternative: supply a corrected formal D01 board or define these as genuine operational metrics with their meaning and calculation. This would require a product decision before implementation.

No blanket authorization to resolve future material conflicts is assumed.


## Live source evidence and limits

- Live file P3nNWP4bZcvk4AezStR52E: 43 top-level Pages, 36 formal groups 10–85, 169 formal boards. All169 independently metadata-verified and Design Context + returned screenshots inspected. The older H18 count163 is stale; live inventory includes169.
- Dashboard1 + Business/Agent40 + Resource/Test36 + Runtime/Security/System64 + Login/User/H5/Shared28 =169. No board count is a route or a PASS count.
- Supporting 00/01/02/03 and snapshot/history/archive90/98/99 are excluded from product-board counts. Snapshot/history is not design authority.
- Shared rules H01–H18 read live from Page192:6. Component variants: Button6:20, Status7:14, Field8:13, Checkbox159:42, Radio160:30, NumberField161:30, TableRow162:36, Tab163:18, Overlay164:28, TreeRow165:26, Pagination166:50, Feedback167:34, WorkflowNode168:58, Timeline169:34, plus foundation5:4 and live variables.
- Tokens: Noto Sans SC preference; title28/40 bold, heading18/28 bold, subheading15/24 medium, body13/22, label12/20 medium, caption11/18. Sidebar194/topbar56; formal per-board dimensions govern. User #0066CC overrides Figma #0066FF. No font/package installation approved.
- Existing exported assets and hashes remain in ASSET_PROVENANCE.md. Assets returned by context must be compared/reused during correction; no invented icons.
- Code Connect map/published component queries are plan/seat restricted. Mapping existence is UNKNOWN, not absent; no upgrade attempted. Repository mapping below is not claimed as Code Connect.
- No explicit keyframe-motion instructions were returned in the inspected context responses; browser motion/a11y validation remains pending, and a comprehensive timeline absence is not asserted.
- Quota failure on2026-09-21 stopped at68 contexts. User's2026-09-22 access check succeeded, then continue authorization resumed audit. A transient transport failure was paused, one ordinary read check succeeded, remaining calls resumed serially. No quota bypass/cache substitution or Figma writes.

## Audit method and interpretation

Every row below preserves pre-correction findings against current route, React component, public Service/Repository and live visible design/spec. States/modal boards share routes. This matrix is a static source/design audit; BROWSER_QA_NOT_RUN means no live-app conformance claim. Expected/current fields are not test results.

Stale inherited native annotations (B01 template label, U07/U08 inherited U03, G06 inherited G04, I14/I15 inherited I08) are recorded as evidence inconsistencies. Current formal visible UI + same-page SPEC + frozen rules govern; they do not authorize a template center or extra routes. H14 explicitly separates independent demo scenarios, versions and actors. Undefined material conflicts still require user approval.

## Cross-cutting violations

1. Generic CRUD exposes manual Knowledge Requirement creation and resource-inappropriate publish/tabs.
2. Manual Business generic-create bypasses modeling; role confirmation alone marks global Ready; accepted proposal does not consistently mutate the shared Blueprint.
3. Enterprise/Published Business Capability provenance and Agent version/required knowledge boundaries need strict separation.
4. Retrieval hits incorrectly mark documents verified; knowledge binding must choose an exact published version with explicit coverage/validity/access confirmation.
5. Runtime reads mutable definitions; actions and transitions need object/revision/actor/task-state enforcement and external-result verification.
6. Security batch-role operation replaces membership instead of additive/idempotent assignment; phone-only import/matching and API consoles drift from formal design.
7. Test PASS cannot alone establish Production Ready; deployment precheck/promotion/rollback states need exact immutable version semantics.
8. User confirmation/edit/submit, full H5, shared failure/conflict/quota states and formal navigation require correction.

## Complete 169-board pre-correction matrix

### 10 工作台 · 268:1158

#### [D01 工作台 · 9:2](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-2)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /dashboard |
| Feature | Dashboard |
| Frozen rule | §5.3,H01,H04 |
| Expected CTA | 查看待办/创建业务/创建Agent；查看业务进展与平台状态 |
| Current CTA | 仅创建业务；快速开始、发布链路替代正式区域 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 事实readiness；五指标加载/失败不可伪零 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1586×992；需按实读截图复原布局/密度/状态；三列待办/进展/平台状态被两列替换；仅D01百分比获准改事实状态 |
| Functional difference | 三列待办/进展/平台状态被两列替换；仅D01百分比获准改事实状态 |
| Severity | HIGH_APPROVED_EXCEPTION |
| Required fix | 按已批准D01例外重建布局，指标从公共读模型计算 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |


### 20 业务中心 · 业务列表与概览 · 268:1159

#### [B01 业务列表 · 9:3](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-3)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses |
| Feature | 业务列表 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 派生业务; 创建业务; 筛选 |
| Current CTA | AI Business Interview; 新增业务中心; 刷新; 编辑; 停用; 新修订 |
| Expected tabs | 全部 / 草稿 / 已发布 |
| Current tabs | status select |
| Expected states | 全部 / 草稿 / 已发布 → status select |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Generic CRUD table; expected list + overview/activity/recommendations; missing derivation and confirmed-fact counts; extra 新增业务中心 bypass |
| Functional difference | Generic CRUD table; expected list + overview/activity/recommendations; missing derivation and confirmed-fact counts; extra 新增业务中心 bypass |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Generic CRUD table; expected list + overview/activity/recommendations; missing derivation and confirmed-fact counts; extra 新增业务中心 bypass |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B19 采购业务概览 · 174:1143](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=174-1143)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id |
| Feature | 采购业务概览 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 进入业务设计器; 查看资源与能力; 查看业务版本差异 |
| Current CTA | 编辑业务定义 / 创建修订草稿; 发布业务版本; Resource Resolution |
| Expected tabs | 概览 / Designer |
| Current tabs | overview/designer/capabilities/versions |
| Expected states | 概览 / Designer → overview/designer/capabilities/versions |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Expected three-column business/resource/version overview; current reuses designer with readonly BPMN |
| Functional difference | Expected three-column business/resource/version overview; current reuses designer with readonly BPMN |
| Severity | Medium |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected three-column business/resource/version overview; current reuses designer with readonly BPMN |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 21 业务中心 · 业务创建 · 268:1160

#### [B02 创建业务 · 9:9](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-9)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/new |
| Feature | 创建业务 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 保存草稿; 继续生成蓝图; 指定已有角色; 确认部门经理; 查看知识需求; 补充数据源; 确认角色; 打开业务设计器 |
| Current CTA | 发送并保存 Active Draft; 继续生成蓝图; 打开业务设计器 |
| Expected tabs | None |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | None |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Expected conversational analysis + blueprint + candidate matching + bottom gap cards; current name/description form and generic alerts; no derived knowledge requirements |
| Functional difference | Expected conversational analysis + blueprint + candidate matching + bottom gap cards; current name/description form and generic alerts; no derived knowledge requirements |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected conversational analysis + blueprint + candidate matching + bottom gap cards; current name/description form and generic alerts; no derived knowledge requirements |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B04 角色匹配确认 · 36:182](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-182)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/new → role mapping dialog |
| Feature | 角色匹配确认 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 取消; 确认角色映射 |
| Current CTA | 确认引用与依赖 (combined) |
| Expected tabs | Role candidate search/radio |
| Current tabs | Select |
| Expected states | Role candidate search/radio → Select |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Standalone role-candidate modal absent; current combined resource dialog requires capability/workflow before role-only confirmation |
| Functional difference | Standalone role-candidate modal absent; current combined resource dialog requires capability/workflow before role-only confirmation |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Standalone role-candidate modal absent; current combined resource dialog requires capability/workflow before role-only confirmation |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B06 角色映射已确认 · 108:415](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=108-415)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/new (confirmed-role state) |
| Feature | 角色映射已确认 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 保存草稿; 继续生成蓝图; 指定已有角色; 查看知识需求; 补充数据源 |
| Current CTA | 确认引用与依赖 |
| Expected tabs | Role Confirmed + Missing Dependency must coexist |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Role Confirmed + Missing Dependency must coexist |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Role-only confirmation state absent; current confirmDependencies sets overall Ready after single capability + optional knowledge |
| Functional difference | Role-only confirmation state absent; current confirmDependencies sets overall Ready after single capability + optional knowledge |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Role-only confirmation state absent; current confirmDependencies sets overall Ready after single capability + optional knowledge |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [I10 采购业务缺口补充 · 147:939](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-939)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer → dependency gap dialog |
| Feature | 采购业务缺口补充 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 查看已有候选能力; 导入补充API文档 |
| Current CTA | Resource Resolution; 确认引用与依赖 |
| Expected tabs | Missing Dependency, candidate unverified |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Missing Dependency, candidate unverified |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Missing dependency-specific context/input/output and candidate-import navigation; generic combined dependency resolver instead |
| Functional difference | Missing dependency-specific context/input/output and candidate-import navigation; generic combined dependency resolver instead |
| Severity | Medium |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing dependency-specific context/input/output and candidate-import navigation; generic combined dependency resolver instead |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 22 业务中心 · 业务设计器 · 268:1161

#### [B03 业务设计器 · 9:10](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-10)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer |
| Feature | 业务设计器 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 保存草稿; 预览; 发布业务版本; 查看变更提案; 查看能力详情 |
| Current CTA | 编辑业务定义; 发布业务版本; 创建 Change Proposal; Resource Resolution |
| Expected tabs | 概览/Designer/Capability/数据与知识/版本; 流程图/角色泳道/Capability/数据流 |
| Current tabs | missing data/knowledge primary tab, generic data textarea |
| Expected states | 概览/Designer/Capability/数据与知识/版本; 流程图/角色泳道/Capability/数据流 → missing data/knowledge primary tab, generic data textarea |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Three columns exist but advice/history/reference content generic; workflow/role/capability/data projections not equivalent; node-specific selection/config missing |
| Functional difference | Three columns exist but advice/history/reference content generic; workflow/role/capability/data projections not equivalent; node-specific selection/config missing |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Three columns exist but advice/history/reference content generic; workflow/role/capability/data projections not equivalent; node-specific selection/config missing |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B05 业务变更提案 · 52:248](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=52-248)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer → proposal modal |
| Feature | 业务变更提案 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 拒绝; 继续修改; 接受变更 |
| Current CTA | 提交待确认提案; 接受提案 |
| Expected tabs | Needs Confirmation |
| Current tabs | new Draft Revision with dependency retained |
| Expected states | Needs Confirmation → new Draft Revision with dependency retained |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Expected before/after impact proposal accept/reject/continue; current description-only create + accept appends description, no changed blueprint/dependency facts |
| Functional difference | Expected before/after impact proposal accept/reject/continue; current description-only create + accept appends description, no changed blueprint/dependency facts |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected before/after impact proposal accept/reject/continue; current description-only create + accept appends description, no changed blueprint/dependency facts |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B07 已接受提醒规则 · 草稿 v1.1 · 108:859](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=108-859)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer (accepted proposal state) |
| Feature | 已接受提醒规则 · 草稿 v1.1 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 保存草稿; 预览; 发布业务版本; 查看变更提案; 查看能力详情 |
| Current CTA | 接受提案; generic designer actions |
| Expected tabs | New revision; notification still unverified; no production replacement |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | New revision; notification still unverified; no production replacement |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Accepted reminder branch and notification dependency absent; accepting only appends description; current state could remain Ready |
| Functional difference | Accepted reminder branch and notification dependency absent; accepting only appends description; current state could remain Ready |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Accepted reminder branch and notification dependency absent; accepting only appends description; current state could remain Ready |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B08 节点与业务表单配置 · 110:973](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=110-973)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer (node configuration) |
| Feature | 节点与业务表单配置 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 指定其他已有角色; 选择已验证能力; 返回流程画布; 编辑字段与预览表单; 查看填写错误示例; 配置回调与事件; 保存节点配置 |
| Current CTA | 编辑业务定义; Resource Resolution (business-wide only) |
| Expected tabs | 平台内 / 外部 API / 混合执行 |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | 平台内 / 外部 API / 混合执行 |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | No node-specific roles/capability/fields/execution mode/callback editor |
| Functional difference | No node-specific roles/capability/fields/execution mode/callback editor |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: No node-specific roles/capability/fields/execution mode/callback editor |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B09 平台内执行节点 · 138:778](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=138-778)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer (internal node state) |
| Feature | 平台内执行节点 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 指定其他已有角色; 选择已验证能力; 返回流程画布; 编辑字段与预览表单; 查看业务实体与字段; 保存节点配置 |
| Current CTA | Generic business-wide editor |
| Expected tabs | 平台内执行 selected |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | 平台内执行 selected |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Internal execution configuration and local transaction/record facts absent |
| Functional difference | Internal execution configuration and local transaction/record facts absent |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Internal execution configuration and local transaction/record facts absent |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B10 混合执行节点 · 138:947](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=138-947)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer (hybrid node state) |
| Feature | 混合执行节点 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 指定其他已有角色; 选择已验证能力; 返回流程画布; 编辑字段与预览表单; 配置回调与事件; 保存节点配置 |
| Current CTA | Generic business-wide editor |
| Expected tabs | 混合执行 selected |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | 混合执行 selected |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Hybrid local record/external execution state and trusted callback correlation absent |
| Functional difference | Hybrid local record/external execution state and trusted callback correlation absent |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Hybrid local record/external execution state and trusted callback correlation absent |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B11 业务字段编辑 · 143:822](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=143-822)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer → field editor |
| Feature | 业务字段编辑 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 取消; 保存字段配置 |
| Current CTA | 保存草稿 |
| Expected tabs | Field name/code/type/required/sensitive/reuse/error |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Field name/code/type/required/sensitive/reuse/error |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Missing structured field editor/sensitivity/reuse/validation; schema textarea only |
| Functional difference | Missing structured field editor/sensitivity/reuse/validation; schema textarea only |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing structured field editor/sensitivity/reuse/validation; schema textarea only |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B13 选择已有数据能力 · 149:941](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=149-941)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer → capability selection |
| Feature | 选择已有数据能力 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 取消; 引用已验证创建能力 |
| Current CTA | 确认引用与依赖 |
| Expected tabs | Published compatible eligible vs candidate unbindable |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Published compatible eligible vs candidate unbindable |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Current selectable published enterprise filter lacks use-case/kind/contract/environment compatibility evidence; combined unrelated dependency save |
| Functional difference | Current selectable published enterprise filter lacks use-case/kind/contract/environment compatibility evidence; combined unrelated dependency save |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Current selectable published enterprise filter lacks use-case/kind/contract/environment compatibility evidence; combined unrelated dependency save |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B14 指定节点全局角色 · 149:969](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=149-969)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer → role selection |
| Feature | 指定节点全局角色 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 取消; 确认采购专员引用 |
| Current CTA | 确认引用与依赖 |
| Expected tabs | Global-role reference; no user assignment |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Global-role reference; no user assignment |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Role dropdown no node context/candidate responsibilities; current role is business-wide, not node-specific |
| Functional difference | Role dropdown no node context/candidate responsibilities; current role is business-wide, not node-specific |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Role dropdown no node context/candidate responsibilities; current role is business-wide, not node-specific |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B16 业务能力关系视图 · 148:931](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=148-931)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer (Capability projection) |
| Feature | 业务能力关系视图 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 保存草稿; 预览; 发布业务版本; 查看变更提案; 查看能力详情 |
| Current CTA | Generic designer actions |
| Expected tabs | Capability projection of same Blueprint |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Capability projection of same Blueprint |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Expected connected blueprint capability relationship graph; current stacked mixed enterprise/business cards |
| Functional difference | Expected connected blueprint capability relationship graph; current stacked mixed enterprise/business cards |
| Severity | Medium |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected connected blueprint capability relationship graph; current stacked mixed enterprise/business cards |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B17 业务数据流视图 · 148:1151](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=148-1151)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/designer (data flow) |
| Feature | 业务数据流视图 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 保存草稿; 预览; 发布业务版本; 查看变更提案; 查看能力详情 |
| Current CTA | Generic designer actions |
| Expected tabs | 数据与知识 / 数据流 projection |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | 数据与知识 / 数据流 projection |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Expected connected data/approved snapshot/contract/API/event/record graph; current readonly schema textarea |
| Functional difference | Expected connected data/approved snapshot/contract/API/event/record graph; current readonly schema textarea |
| Severity | Medium |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected connected data/approved snapshot/contract/API/event/record graph; current readonly schema textarea |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 23 业务中心 · 业务能力 · 268:1162

#### [C01 业务能力详情 · 28:589](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-589)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/capabilities; current /resources/capabilities/:id |
| Feature | 业务能力详情 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 查看权限; 测试能力; 创建新版本; 打开业务设计器; 查看依赖影响 |
| Current CTA | 管理能力契约 (directory); generic edit/validate/publish at resource route |
| Expected tabs | 概览/Designer/Capability/数据与知识/版本; immutable version |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | 概览/Designer/Capability/数据与知识/版本; immutable version |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Expected read-only Published Business Capability with business/version provenance, permission/input-output/execution/dependencies; current mixed capability listing and generic editable resource detail |
| Functional difference | Expected read-only Published Business Capability with business/version provenance, permission/input-output/execution/dependencies; current mixed capability listing and generic editable resource detail |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected read-only Published Business Capability with business/version provenance, permission/input-output/execution/dependencies; current mixed capability listing and generic editable resource detail |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [C02 创建业务能力新版本 · 172:1110](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=172-1110)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/capabilities → revision modal |
| Feature | 创建业务能力新版本 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 取消; 保存 Capability Draft |
| Current CTA | Generic 新修订 / edit |
| Expected tabs | New Draft; old Agent references unchanged |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | New Draft; old Agent references unchanged |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Generic resource revision lacks Business-owned capability draft context, fixed code and full diff/test gates |
| Functional difference | Generic resource revision lacks Business-owned capability draft context, fixed code and full diff/test gates |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Generic resource revision lacks Business-owned capability draft context, fixed code and full diff/test gates |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 24 业务中心 · 业务版本 · 268:1163

#### [B12 业务版本发布检查 · 147:996](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-996)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/versions → publish check |
| Feature | 业务版本发布检查 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 补齐能力与知识; 查看业务发布通过示例 |
| Current CTA | 取消; 确认发布不可变版本 |
| Expected tabs | Blocked with deficits; no ignore-risk publication |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Blocked with deficits; no ignore-risk publication |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Current gate checks one role/capability/workflow + optional knowledge only; missing structured required dependency/test checks |
| Functional difference | Current gate checks one role/capability/workflow + optional knowledge only; missing structured required dependency/test checks |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Current gate checks one role/capability/workflow + optional knowledge only; missing structured required dependency/test checks |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B15 业务发布已通过示例 · 147:1010](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-1010)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/versions (publish success) |
| Feature | 业务发布已通过示例 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 进入Agent业务装配; 查看版本差异 |
| Current CTA | No dedicated success state/next-step CTAs |
| Expected tabs | Immutable BusinessVersion; existing instances unchanged |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Immutable BusinessVersion; existing instances unchanged |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Business publish only sets status; does not generate Published Business Capabilities for assembly |
| Functional difference | Business publish only sets status; does not generate Published Business Capabilities for assembly |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Business publish only sets status; does not generate Published Business Capabilities for assembly |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [B18 业务版本与差异 · 152:1161](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=152-1161)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /businesses/:id/versions → diff modal |
| Feature | 业务版本与差异 |
| Frozen rule | F9 5.1 generated Knowledge Requirement; F9 5.2 dynamic Business modeling / derivation; F9 5.3 fact-based readiness; F9 5.4 resource references require confirmation; F9 5.5 global role vs per-business policy; F9 5.6 three capability layers |
| Expected CTA | 关闭; 取消; 检查业务发布条件 |
| Current CTA | Revision History table |
| Expected tabs | Old version readonly; no automatic instance migration |
| Current tabs | Generic overview / designer / capabilities / versions |
| Expected states | Old version readonly; no automatic instance migration |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Current terms | Business Definition; Business Version; Enterprise Capability; Published Business Capability; Global Business Role; Knowledge Requirement |
| Visual difference | Revision table only; no structured production-vs-draft Workflow/Rule/Schema/Permission/Dependency diff |
| Functional difference | Revision table only; no structured production-vs-draft Workflow/Rule/Schema/Permission/Dependency diff |
| Severity | Medium |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Revision table only; no structured production-vs-draft Workflow/Rule/Schema/Permission/Dependency diff |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 30 Agent中心 · 列表与概览 · 268:1164

#### [A01 Agent中心 · 9:4](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-4)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents |
| Feature | Agent中心 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 更多操作; 创建 Agent; 编辑 Builder; 查看模型策略; 进入测试 |
| Current CTA | 新增Agent中心; 刷新; 编辑; 停用; 新修订 |
| Expected tabs | 概览/关联业务/Capability/知识/测试/发布 |
| Current tabs | no selected-agent pane |
| Expected states | 概览/关联业务/Capability/知识/测试/发布 → no selected-agent pane |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Expected two-pane cards + selected Agent overview/dependency graph/version/health; generic table instead; no named create-and-assemble flow |
| Functional difference | Expected two-pane cards + selected Agent overview/dependency graph/version/health; generic table instead; no named create-and-assemble flow |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected two-pane cards + selected Agent overview/dependency graph/version/health; generic table instead; no named create-and-assemble flow |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A04 Agent基本信息 · 109:489](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=109-489)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents → create modal |
| Feature | Agent基本信息 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 创建并进入装配 |
| Current CTA | 取消; 保存 |
| Expected tabs | Name/code/purpose required; no publication or grants |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Name/code/purpose required; no publication or grants |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Missing stable unique code/default interaction/admin/model policy inheritance fields and create→builder navigation |
| Functional difference | Missing stable unique code/default interaction/admin/model policy inheritance fields and create→builder navigation |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing stable unique code/default interaction/admin/model policy inheritance fields and create→builder navigation |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A12 企业服务Agent概览 · 174:1385](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=174-1385)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id |
| Feature | 企业服务Agent概览 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 编辑Agent装配; 查看权限矩阵; 比较候选版本 |
| Current CTA | 打开 Agent Builder; 预览权限矩阵; 测试草稿; 保存草稿 |
| Expected tabs | 概览/Builder (other header tabs in context) |
| Current tabs | assembly/knowledge/model/dependencies/version on overview |
| Expected states | 概览/Builder (other header tabs in context) → assembly/knowledge/model/dependencies/version on overview |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Expected read-only three-column overview with production/candidate versions; current builder composition reused even overview |
| Functional difference | Expected read-only three-column overview with production/candidate versions; current builder composition reused even overview |
| Severity | Medium |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected read-only three-column overview with production/candidate versions; current builder composition reused even overview |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 31 Agent中心 · 业务装配 · 268:1165

#### [A03 Agent装配 · 28:343](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-343)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder |
| Feature | Agent装配 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 测试草稿; 保存草稿; 添加已有业务; 配置模型策略; 预览权限矩阵; 确认组合建议 |
| Current CTA | 测试草稿; 保存草稿; capability checkboxes; 预览权限矩阵; 查看只读契约 |
| Expected tabs | 概览/Builder/Capability/知识/模型策略/测试/版本/发布 |
| Current tabs | fewer mixed secondary tabs; Draft with locked versions and blockers |
| Expected states | 概览/Builder/Capability/知识/模型策略/测试/版本/发布 → fewer mixed secondary tabs; Draft with locked versions and blockers |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Formal three-column Business/version selection, grouped capability map, explicit ambiguity + integration checks missing; current inline capability cards and generic alerts |
| Functional difference | Formal three-column Business/version selection, grouped capability map, explicit ambiguity + integration checks missing; current inline capability cards and generic alerts |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Formal three-column Business/version selection, grouped capability map, explicit ambiguity + integration checks missing; current inline capability cards and generic alerts |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A05 多选业务与版本 · 121:511](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=121-511)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder → business selection |
| Feature | 多选业务与版本 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 应用业务选择 |
| Current CTA | Inline capability checkboxes; 保存草稿 |
| Expected tabs | Explicit published Business/Capability versions; unpublished disabled |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Explicit published Business/Capability versions; unpublished disabled |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Business/version selection modal missing; individual published capability checkboxes only, no draft-preserving cancel/apply preview |
| Functional difference | Business/version selection modal missing; individual published capability checkboxes only, no draft-preserving cancel/apply preview |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Business/version selection modal missing; individual published capability checkboxes only, no draft-preserving cancel/apply preview |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A06 组合冲突与澄清策略 · 123:536](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=123-536)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder → conflict modal |
| Feature | 组合冲突与澄清策略 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 拒绝; 返回装配修改; 确认澄清策略 |
| Current CTA | Model Policy 澄清策略 textarea; 保存草稿 |
| Expected tabs | Router-only change; Business/Knowledge/Permission unchanged |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Router-only change; Business/Knowledge/Permission unchanged |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | No structured ambiguity/impact proposal; strategy textarea only; no accept/reject flow preserving unresolved dependencies |
| Functional difference | No structured ambiguity/impact proposal; strategy textarea only; no accept/reject flow preserving unresolved dependencies |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: No structured ambiguity/impact proposal; strategy textarea only; no accept/reject flow preserving unresolved dependencies |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A07 Agent权限矩阵 · 110:1178](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=110-1178)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (permission preview) |
| Feature | Agent权限矩阵 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 返回 Agent 装配; 查看业务角色; 查看权限测试用例 |
| Current CTA | 预览权限矩阵; modal close |
| Expected tabs | Capability tab; immutable version preview; allowed / conditional / denied / non-business permission |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Capability tab; immutable version preview; allowed / conditional / denied / non-business permission |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Expected read-only full matrix with required role, data scope, conditions, allow/conditional/deny and evidence; current generic capability/type/scope/Runtime modal omits evidence and scenario states |
| Functional difference | Expected read-only full matrix with required role, data scope, conditions, allow/conditional/deny and evidence; current generic capability/type/scope/Runtime modal omits evidence and scenario states |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected read-only full matrix with required role, data scope, conditions, allow/conditional/deny and evidence; current generic capability/type/scope/Runtime modal omits evidence and scenario states |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A08 已应用两业务装配 · 122:515](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=122-515)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (two-business applied state) |
| Feature | 已应用两业务装配 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 测试草稿; 保存草稿; 添加已有业务; 配置模型策略; 预览权限矩阵; 确认组合建议 |
| Current CTA | 测试草稿; 保存草稿; capability checkboxes; 预览权限矩阵 |
| Expected tabs | Draft; 2 Business / 11 capabilities sample from selected facts; integration/ambiguity remain blocked |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Draft; 2 Business / 11 capabilities sample from selected facts; integration/ambiguity remain blocked |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Expected selected Business/version count and resulting capability map; deselected Business visibly inactive, old published state untouched; inline current capability toggles have no Business-level applied selection state |
| Functional difference | Expected selected Business/version count and resulting capability map; deselected Business visibly inactive, old published state untouched; inline current capability toggles have no Business-level applied selection state |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected selected Business/version count and resulting capability map; deselected Business visibly inactive, old published state untouched; inline current capability toggles have no Business-level applied selection state |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A09 组合冲突已确认 · 122:698](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=122-698)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (three-business conflict confirmed) |
| Feature | 组合冲突已确认 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 测试草稿; 保存草稿; 添加已有业务; 配置模型策略; 预览权限矩阵; 重新查看澄清规则 |
| Current CTA | 测试草稿; 保存草稿; capability checkboxes; 预览权限矩阵 |
| Expected tabs | 3 Business / 18 sample capabilities; Router confirmed but production remains blocked |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | 3 Business / 18 sample capabilities; Router confirmed but production remains blocked |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Expected Router clarification confirmation state, re-open rule action and retained integration blocker; current strategy textarea has no confirmation/impact state |
| Functional difference | Expected Router clarification confirmation state, re-open rule action and retained integration blocker; current strategy textarea has no confirmation/impact state |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected Router clarification confirmation state, re-open rule action and retained integration blocker; current strategy textarea has no confirmation/impact state |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A10 两业务组合冲突已确认 · 122:888](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=122-888)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (two-business conflict confirmed) |
| Feature | 两业务组合冲突已确认 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 测试草稿; 保存草稿; 添加已有业务; 配置模型策略; 预览权限矩阵; 确认组合建议 |
| Current CTA | 测试草稿; 保存草稿; capability checkboxes; 预览权限矩阵 |
| Expected tabs | 概览/Builder/Capability/知识/模型策略/测试/版本/发布; two locked Business versions;11 sample capabilities;1 integration pending;Router confirmed |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | 概览/Builder/Capability/知识/模型策略/测试/版本/发布; two locked Business versions;11 sample capabilities;1 integration pending;Router confirmed |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Formal two-Business applied selection + confirmed Router state absent; integration blocker must remain after clarification. Live context/screenshot verified by main auditor (not re-fetched here). |
| Functional difference | Formal two-Business applied selection + confirmed Router state absent; integration blocker must remain after clarification. Live context/screenshot verified by main auditor (not re-fetched here). |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Formal two-Business applied selection + confirmed Router state absent; integration blocker must remain after clarification. Live context/screenshot verified by main auditor (not re-fetched here). |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED_BY_MAIN |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [A11 Agent知识挂载与版本 · 146:933](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-933)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (knowledge modal) |
| Feature | Agent知识挂载与版本 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 保存知识挂载 |
| Current CTA | Published knowledge checkboxes; 保存草稿 |
| Expected tabs | Required knowledge locked; Extra Knowledge selectable; index follows knowledge version; access intersection; blockers preserved |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Required knowledge locked; Extra Knowledge selectable; index follows knowledge version; access intersection; blockers preserved |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Current terms | Agent Draft; Agent Version; Published Business Capability; Capability Router; Business Required Knowledge; Extra Knowledge; Effective Permission preview |
| Visual difference | Current flat published-knowledge checkbox list omits locked Business Required Knowledge vs editable Extra Knowledge distinction, fixed version/index/access policy and dependency/permission retest notice |
| Functional difference | Current flat published-knowledge checkbox list omits locked Business Required Knowledge vs editable Extra Knowledge distinction, fixed version/index/access policy and dependency/permission retest notice |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Current flat published-knowledge checkbox list omits locked Business Required Knowledge vs editable Extra Knowledge distinction, fixed version/index/access policy and dependency/permission retest notice |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 32 Agent中心 · 模型策略 · 268:1166

#### [A02 模型策略 · 9:15](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-15)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (model policy tab) |
| Feature | 模型策略 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 在测试环境运行; 发布新版本; 测试当前策略 |
| Current CTA | 测试草稿; 保存草稿; model selector |
| Expected tabs | 模型策略; Draft vs current production unchanged; Fast/Reasoning/Vision/Reranker/Fallback; Embedding index-bound; model usage metrics not Business completeness |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | 模型策略; Draft vs current production unchanged; Fast/Reasoning/Vision/Reranker/Fallback; Embedding index-bound; model usage metrics not Business completeness |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Expected two-column model routing/runtime limits/budget/egress + policy summary/inheritance/usage/resource-pool workspace; current only Chat selector and strategy textarea |
| Functional difference | Expected two-column model routing/runtime limits/budget/egress + policy summary/inheritance/usage/resource-pool workspace; current only Chat selector and strategy textarea |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Expected two-column model routing/runtime limits/budget/egress + policy summary/inheritance/usage/resource-pool workspace; current only Chat selector and strategy textarea |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [M04 选择已配置模型 · 52:247](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=52-247)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (model chooser) |
| Feature | 选择已配置模型 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 应用所选模型 |
| Current CTA | Native registered Chat select; 保存草稿 |
| Expected tabs | Eligible registered enabled verified model; cloud blocked by local-only policy; task mismatch and unverified rows disabled |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Eligible registered enabled verified model; cloud blocked by local-only policy; task mismatch and unverified rows disabled |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Missing candidate chooser, task/environment/protocol/verified capability/data location filter reasons; current filters only enabled Chat |
| Functional difference | Missing candidate chooser, task/environment/protocol/verified capability/data location filter reasons; current filters only enabled Chat |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing candidate chooser, task/environment/protocol/verified capability/data location filter reasons; current filters only enabled Chat |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [M11 视觉模型选择 · 97:377](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=97-377)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (Vision chooser) |
| Feature | 视觉模型选择 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 应用所选模型 |
| Current CTA | Native Chat select only |
| Expected tabs | Vision capability required; non-Vision, cloud-disallowed and unverified models unavailable |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Vision capability required; non-Vision, cloud-disallowed and unverified models unavailable |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Vision chooser absent; current Chat-only select. Formal selected candidate is Vision but shared subtitle/footer still says reasoning/70B; derive selected model label from actual selected record, not copied demo text |
| Functional difference | Vision chooser absent; current Chat-only select. Formal selected candidate is Vision but shared subtitle/footer still says reasoning/70B; derive selected model label from actual selected record, not copied demo text |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Vision chooser absent; current Chat-only select. Formal selected candidate is Vision but shared subtitle/footer still says reasoning/70B; derive selected model label from actual selected record, not copied demo text |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [M12 重排模型选择 · 97:415](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=97-415)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (Reranker chooser) |
| Feature | 重排模型选择 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 应用所选模型 |
| Current CTA | Native Chat select only |
| Expected tabs | Reranker interface verified; other capability kinds unavailable |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Reranker interface verified; other capability kinds unavailable |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Reranker chooser absent; current Chat-only select. Formal selected candidate is Reranker but copied subtitle/footer still names reasoning/70B; derive labels from selected record |
| Functional difference | Reranker chooser absent; current Chat-only select. Formal selected candidate is Reranker but copied subtitle/footer still names reasoning/70B; derive labels from selected record |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Reranker chooser absent; current Chat-only select. Formal selected candidate is Reranker but copied subtitle/footer still names reasoning/70B; derive labels from selected record |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [M13 生效模型策略与资源治理 · 110:1363](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=110-1363)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (effective model policy) |
| Feature | 生效模型策略与资源治理 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 编辑部署覆盖; 验证生效策略; 查看覆盖冲突示例; 查看配额超限示例; 查看模型停用影响 |
| Current CTA | Native Chat select; strategy textarea |
| Expected tabs | EffectivePolicy inheritance; stronger lower limits allowed; mandatory data-egress constraints cannot be relaxed; production current version unchanged |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | EffectivePolicy inheritance; stronger lower limits allowed; mandatory data-egress constraints cannot be relaxed; production current version unchanged |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Missing Platform/Agent/Deployment effective-policy table, immutable snapshot explanation, override constraints, resource-pool/quotas/fallback state and conflict/impact links |
| Functional difference | Missing Platform/Agent/Deployment effective-policy table, immutable snapshot explanation, override constraints, resource-pool/quotas/fallback state and conflict/impact links |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing Platform/Agent/Deployment effective-policy table, immutable snapshot explanation, override constraints, resource-pool/quotas/fallback state and conflict/impact links |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [M14 向量模型与索引重建 · 128:629](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-629)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (Embedding/index dialog) |
| Feature | 向量模型与索引重建 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 前往模型配置; 开始索引切换 (disabled while no valid target/index) |
| Current CTA | No matching action |
| Expected tabs | Old index serves existing version; rebuild/validate/publish then explicit reference migration; direct replacement prohibited |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Old index serves existing version; rebuild/validate/publish then explicit reference migration; direct replacement prohibited |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Missing index-coupled model change explanation and blocked switch state; no navigation to model registration/verified index migration |
| Functional difference | Missing index-coupled model change explanation and blocked switch state; no navigation to model registration/verified index migration |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing index-coupled model change explanation and blocked switch state; no navigation to model registration/verified index migration |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |

#### [M19 模型额度校验错误 · 172:1200](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=172-1200)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:id/builder (model-policy validation error) |
| Feature | 模型额度校验错误 |
| Frozen rule | F9 5.6 Published Business Capability assembly; F9 5.7 Agent ownership boundary; F9 5.13 immutable version/deployment |
| Expected CTA | 关闭; 取消; 返回修正策略 |
| Current CTA | No matching validation-error flow |
| Expected tabs | Positive integer concurrency/RPM/TPM/output; bounded timeout; nonnegative budget; preserve input and unchanged effective revision |
| Current tabs | Generic assembly / knowledge / model / dependencies / version |
| Expected states | Positive integer concurrency/RPM/TPM/output; bounded timeout; nonnegative budget; preserve input and unchanged effective revision |
| Current states | See functional difference; generic record status and revision lifecycle do not realize all formal states |
| Expected terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Current terms | Model Registry; Agent Model Policy; Effective Policy; Embedding / Index Version |
| Visual difference | Missing quota inputs and field-level validation errors; need preserve rejected draft input and prior effective policy with zero partial application |
| Functional difference | Missing quota inputs and field-level validation errors; need preserve rejected draft input and prior effective policy with zero partial application |
| Severity | High |
| Required fix | Restore formal board layout and named actions on the mapped route/dialog; persist facts and validations through frontend Service/Repository without changing backend or frozen ownership. Resolve: Missing quota inputs and field-level validation errors; need preserve rejected draft input and prior effective policy with zero partial application |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | FOUND_NOT_FIXED; BROWSER_QA_NOT_RUN |


### 40 资源中心 · 知识库 · 268:1167

#### [K01 知识库 · 9:5](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-5)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge |
| Feature | Knowledge Center |
| Frozen rule | §5.1,§5.4 |
| Expected CTA | 上传文档; 新建知识库; 打开检索测试; 网页来源; FAQ; 查看全部需求; 查看/绑定 |
| Current CTA | 检索测试; 新增知识中心; 刷新; 详情; 编辑; 新修订/停用 |
| Expected tabs | 知识库/知识需求/检索测试 |
| Current tabs | 无 |
| Expected states | 已发布知识库、待更新；自动生成需求待补充/已满足 |
| Current states | 通用 Draft/Published/enabled/disabled |
| Expected terms | KnowledgeAsset;KnowledgeRequirement |
| Current terms | 知识中心;Knowledge Reference |
| Visual difference | Source composition vs inspected Figma: 缺知识需求摘要表、右侧知识概览/检索卡/快捷内容；现为单表; browser pixel QA pending |
| Functional difference | Catalog generic CRUD错误CTA；新建表单自由填模型引用且缺重排模型/来源；K01上传入口缺失 |
| Severity | High |
| Required fix | 拆成知识库列表+自动需求摘要+右栏，显式知识资产创建与上传操作 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K04 上传知识文档 · 52:249](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=52-249)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Upload knowledge document modal |
| Frozen rule | §5.1,§5.4 |
| Expected CTA | 关闭; 重新选择文件; 取消; 保存为知识草稿 |
| Current CTA | 关闭; 文件选择; 上传至当前草稿 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 选中文件→草稿；业务需求仍未满足；保留目标版本上下文 |
| Current states | 文件→待解析；错误提示 |
| Expected terms | Knowledge Draft |
| Current terms | 待解析 |
| Visual difference | Source composition vs inspected Figma: 缺需求来源摘要、目标知识版本、访问范围与处理流程说明; browser pixel QA pending |
| Functional difference | 上传只在草稿详情可达，缺K01/K02上下文路径；关联需求信息未传递 |
| Severity | Medium |
| Required fix | 保持统一草稿上传服务，补充来源上下文与正式Modal内容 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K06 新建知识库 · 109:436](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=109-436)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge |
| Feature | Create Knowledge Library modal |
| Frozen rule | §5.1,§5.4 |
| Expected CTA | 关闭; 取消; 创建知识库 |
| Current CTA | 关闭; 取消; 保存 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 初始草稿；不满足需求；向量/重排注册模型选择 |
| Current states | Draft；模型/访问范围/版本任意文本 |
| Expected terms | 新建知识库;KnowledgeAsset |
| Current terms | 新增知识中心 |
| Visual difference | Source composition vs inspected Figma: 通用名称说明表单与正式字段/警示/页脚不同; browser pixel QA pending |
| Functional difference | 缺注册模型选择、重排模型、内容来源；名称称新增知识中心 |
| Severity | High |
| Required fix | 专用新建知识库表单，已有模型选择，不生成Requirement |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K07 知识库文档与版本 · 110:477](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=110-477)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Knowledge documents/version state |
| Frozen rule | §5.1,§5.4 |
| Expected CTA | 上传文档; 添加网页/FAQ; 检索测试; 查看解析失败/索引完成示例; 更换向量模型/重建索引; 编辑知识库与访问范围; 发布草稿版本(禁用) |
| Current CTA | 网页/FAQ来源; 检索验证; 上传文档; 发布知识版本; 解析/索引; 解析场景选择 |
| Expected tabs | 知识库/知识需求/版本 |
| Current tabs | 无 |
| Expected states | 解析中；索引/验证待执行；当前发布版继续服务；禁止发布 |
| Current states | 文档待解析/待检索验证/解析失败；发布对话可打开 |
| Expected terms | Knowledge Version;Index |
| Current terms | 文档与版本 |
| Visual difference | Source composition vs inspected Figma: 缺文档预览、处理时间线、索引详情和访问管理; browser pixel QA pending |
| Functional difference | 将处理动作暴露为每行解析按钮/开发场景下拉；缺索引重建/设置；发布disabled位置不符 |
| Severity | High |
| Required fix | 以同一详情页生命周期状态实现文档、索引、访问与发布区 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K09 文档解析失败 · 145:792](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=145-792)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Parsing failure state |
| Frozen rule | §5.1 |
| Expected CTA | 重新解析; 上传文档; 检索测试; 查看索引完成示例; 编辑知识库; 发布禁用 |
| Current CTA | 重试解析; 解析场景选择; 发布知识版本 |
| Expected tabs | 知识库/知识需求/版本 |
| Current tabs | 无 |
| Expected states | 失败原因/失败页显示；旧发布版本可用；草稿不可发布 |
| Current states | 解析失败仅Status；可重试 |
| Expected terms | 解析失败;旧版本可用 |
| Current terms | 解析失败 |
| Visual difference | Source composition vs inspected Figma: 缺错误原因与处理时间线；页面为简化双卡; browser pixel QA pending |
| Functional difference | 错误原因未存储；失败不具备解析阶段证据 |
| Severity | Medium |
| Required fix | 通过Repository记录任务阶段/错误证据，保留旧版本并呈现重试状态 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K10 索引完成待验证 · 145:941](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=145-941)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Index ready awaiting verification |
| Frozen rule | §5.1 |
| Expected CTA | 检索测试; 编辑知识库/访问范围; 重建索引; 发布草稿版本禁用 |
| Current CTA | 检索验证; 发布知识版本; 解析/索引 |
| Expected tabs | 知识需求/版本 |
| Current tabs | 无 |
| Expected states | 索引已完成、待检索验证，不能发布 |
| Current states | 待检索验证；打开发布对话后禁用确认 |
| Expected terms | 索引就绪;待检索验证 |
| Current terms | 待检索验证 |
| Visual difference | Source composition vs inspected Figma: 索引/访问/当前历史版本侧栏缺失; browser pixel QA pending |
| Functional difference | 没有库级当前索引证据，按钮状态与验证阶段不一致 |
| Severity | High |
| Required fix | 建立可展示的知识版本验证状态，发布门禁与服务一致 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K12 知识v1.3已发布 · 145:1240](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=145-1240)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Published knowledge version result |
| Frozen rule | §5.1 |
| Expected CTA | 查看业务知识需求; 上传文档/添加来源指向新草稿; 检索测试; 编辑知识库/索引 |
| Current CTA | 创建知识修订; 检索验证; 网页/FAQ来源(禁用) |
| Expected tabs | 知识需求/版本 |
| Current tabs | 无 |
| Expected states | v1.3已发布；v1.2保留绑定；新引用显式选择 |
| Current states | Published；revise产生新记录并复制文档 |
| Expected terms | Published Knowledge Version;旧绑定保持 |
| Current terms | Published;创建知识修订 |
| Visual difference | Source composition vs inspected Figma: 缺当前/历史索引和绑定解释及查看需求CTA; browser pixel QA pending |
| Functional difference | 旧版不被修改已有服务保护正确；新修订CTA未见于该正式状态，正式查看需求路径缺失 |
| Severity | Medium |
| Required fix | 保留不可变服务边界，恢复正式发布结果布局和显式需求绑定导航 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K14 知识库设置与访问权限 · 146:831](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-831)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Knowledge settings/access modal |
| Frozen rule | §5.1,§5.5 |
| Expected CTA | 关闭; 取消; 保存知识库设置 |
| Current CTA | 详情页无设置入口；列表通用编辑 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 管理角色/检索角色/组织数据范围/敏感策略/当前只读版本/修改草稿 |
| Current states | access单文本字段 |
| Expected terms | 知识库设置与访问权限 |
| Current terms | 访问范围 |
| Visual difference | Source composition vs inspected Figma: 正式720px配置表单完全缺失; browser pixel QA pending |
| Functional difference | 无角色选择、权限范围影响说明、只读发布版本；不能假定Agent绑定授予访问 |
| Severity | High |
| Required fix | 实现知识设置草稿公共服务和正式弹层，仅Mock模拟不引入真实权限引擎 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K15 网页与FAQ知识来源 · 146:882](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-882)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Web/FAQ source modal |
| Frozen rule | §5.1,§5.4 |
| Expected CTA | 关闭; 取消; 保存来源草稿 |
| Current CTA | 网页/FAQ来源; 关闭; 添加来源 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 来源类型/名称/URL/范围/FAQ问答/目标版本；草稿队列 |
| Current states | 类型选择+问题/答案或网页标题/URL/内容；待解析 |
| Expected terms | 来源草稿 |
| Current terms | 添加来源 |
| Visual difference | Source composition vs inspected Figma: 缺目标版本/抓取范围/底部取消，表单布局不同; browser pixel QA pending |
| Functional difference | 不访问外网且草稿保存正确；缺正式完整字段与保存文案 |
| Severity | Medium |
| Required fix | 补字段和明确当前目标草稿，复用createKnowledgeSource；不要实际抓取网络 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K16 发布知识版本确认 · 147:1024](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-1024)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Publish Knowledge confirmation |
| Frozen rule | §5.1 |
| Expected CTA | 确认发布知识版本; 返回检索验证 |
| Current CTA | 确认发布; 关闭 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 当前索引/引用/权限校验通过；旧版继续服务；不迁移绑定 |
| Current states | 任意文档已验证即可启用按钮；Service要求全部已验证 |
| Expected terms | 确认发布知识版本 |
| Current terms | 确认发布 |
| Visual difference | Source composition vs inspected Figma: 缺索引、作用域、生效/旧绑定说明; browser pixel QA pending |
| Functional difference | 前端some与Service all门禁不一致；验证由retrieve自动置位绕过显式人工确认 |
| Severity | High |
| Required fix | 统一all门禁和验证证据，补返回验证与正式发布摘要 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 41 资源中心 · 知识需求 · 268:1168

#### [K02 知识需求 · 9:14](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-14)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/requirements |
| Feature | Generated Requirement list/detail |
| Frozen rule | §5.1,§5.4 |
| Expected CTA | 批量匹配; 查看未满足; 来源业务/状态筛选; 上传文档; 创建知识库; 绑定已有知识; 查看/绑定 |
| Current CTA | 新增知识需求; 刷新; 详情; 编辑; 停用/启用; 依赖影响 |
| Expected tabs | 知识库/知识需求 |
| Current tabs | 无 |
| Expected states | 自动业务来源；待补充/已满足/高优先级；需求推荐/生成记录 |
| Current states | Missing Dependency/Confirmed及通用enabled/disabled |
| Expected terms | Knowledge Requirement;自动生成 |
| Current terms | 新增知识需求;Business Reference |
| Visual difference | Source composition vs inspected Figma: 缺指标、需求右详情/来源/推荐与生成记录；单表; browser pixel QA pending |
| Functional difference | 手工创建Requirement；任意编辑knowledge/version引用不检查Published/覆盖/有效期/权限 |
| Severity | Critical |
| Required fix | 禁手工需求创建，专用只读来源+补充/绑定/验证流程，经Service产出和校验 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K03 绑定知识库版本 · 36:183](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-183)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/requirements |
| Feature | Bind published knowledge modal |
| Frozen rule | §5.1 |
| Expected CTA | 关闭; 取消; 确认绑定版本 |
| Current CTA | 通用编辑→保存 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 选择已发布具体版本，核实覆盖/有效期/权限；成功需求满足并反向引用 |
| Current states | 手填knowledge/version且无binding validation |
| Expected terms | 绑定知识库版本 |
| Current terms | 编辑知识需求 |
| Visual difference | Source composition vs inspected Figma: 缺版本选项卡和人工核对checkbox/锁定说明; browser pixel QA pending |
| Functional difference | 没有专用绑定服务；字符串保存可以伪造绑定与满足 |
| Severity | Critical |
| Required fix | 公开bindRequirement服务+已发布版本选择/确认，失败保留选择 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K05 知识需求已绑定 · 108:608](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=108-608)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/requirements |
| Feature | Requirement bound state |
| Frozen rule | §5.1 |
| Expected CTA | 批量匹配; 查看未满足; 查看/重新绑定; 上传文档; 创建知识库 |
| Current CTA | 通用详情/编辑/停用/新增 |
| Expected tabs | 知识库/知识需求 |
| Current tabs | 无 |
| Expected states | 已满足计数增加；固定版本已绑定；生成/确认记录 |
| Current states | Confirmed fixture或任意编辑字段 |
| Expected terms | 已满足;绑定版本 |
| Current terms | Confirmed |
| Visual difference | Source composition vs inspected Figma: 正式状态与右详情/计数没有实现; browser pixel QA pending |
| Functional difference | 未记录绑定校验证据/反向引用；旧截图残留badge以原生成功说明为准待最终QA核实 |
| Severity | High |
| Required fix | 绑定成功后刷新原上下文和来源证据，保持旧发布引用 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 42 资源中心 · 检索测试 · 268:1169

#### [K08 知识检索测试 · 110:725](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=110-725)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/retrieval |
| Feature | Retrieval test |
| Frozen rule | §5.1 |
| Expected CTA | 运行检索示例; 查看无召回示例; 定位原文; 确认本次检索验证; 返回文档与版本 |
| Current CTA | 运行检索 |
| Expected tabs | 知识需求/检索测试 |
| Current tabs | 无 |
| Expected states | 结果有引用/版本/索引/身份/权限/参数与校验清单，人工确认后通过 |
| Current states | 命中显示title/excerpt/source/score；任意命中将doc置已验证 |
| Expected terms | 检索验证;来源与权限 |
| Current terms | Knowledge Version;Score |
| Visual difference | Source composition vs inspected Figma: 右栏验证范围/参数/检查项和原文定位缺失; browser pixel QA pending |
| Functional difference | retrieve()读取即写验证状态；缺显式确认和版本/权限证据；静态corpus在service文件而非Repository |
| Severity | Critical |
| Required fix | 检索只读；独立确认验证Service记录证据；Repository提供Mock语料/参数/场景 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K11 检索验证通过待发布 · 145:1086](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=145-1086)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/knowledge/:id |
| Feature | Verified draft awaiting publication |
| Frozen rule | §5.1 |
| Expected CTA | 发布草稿版本→K16; 检索测试; 编辑知识库等 |
| Current CTA | 发布知识版本; 解析/索引 |
| Expected tabs | 知识需求/版本 |
| Current tabs | 无 |
| Expected states | 全部验证通过、可发布；旧v1.2继续服务 |
| Current states | doc已验证由检索命中自动置位 |
| Expected terms | 验证通过待发布 |
| Current terms | 已验证 |
| Visual difference | Source composition vs inspected Figma: 缺正式验证完成时间线、索引信息和版本侧栏; browser pixel QA pending |
| Functional difference | 未证明当前版本全部引用/权限验证；发布按钮门禁不足 |
| Severity | High |
| Required fix | 显式验证后进入该状态，保留旧绑定与发布确认 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [K13 检索无结果 · 145:1393](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=145-1393)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/retrieval |
| Feature | No retrieval result state |
| Frozen rule | §5.1 |
| Expected CTA | 重新运行检索; 返回文档与版本; 定位/验证禁用 |
| Current CTA | 运行检索; 空态提示 |
| Expected tabs | 知识需求/检索测试 |
| Current tabs | 无 |
| Expected states | 0召回，资料不足，不得给无来源答案，禁确认 |
| Current states | Empty没有检索结果 |
| Expected terms | 未发现可用来源 |
| Current terms | 没有检索结果 |
| Visual difference | Source composition vs inspected Figma: 缺保留查询布局中的来源空卡、禁用验证与回文档CTA; browser pixel QA pending |
| Functional difference | 不可体现检查项与证据不足；未命中不置位但先前命中已置位风险 |
| Severity | Medium |
| Required fix | 同一检索页实现零召回状态和验证阻断/上下文返回 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 43 资源中心 · 数据源 · 268:1170

#### [I01 数据与集成 · 9:13](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-13)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/data-sources |
| Feature | Data-source registry/detail |
| Frozen rule | §5.4,§5.6 |
| Expected CTA | 添加数据库; 添加API; 类型筛选; 重新发现能力; 测试连接; 查看删除影响; 标记弃用 |
| Current CTA | 新增数据与集成; 依赖影响; 刷新; 详情; 编辑; 停用/启用 |
| Expected tabs | 数据源/能力目录；右侧基本信息/能力发现/关联业务/操作日志 |
| Current tabs | 无 |
| Expected states | 健康/待验证；已发现候选；新源关联业务0；生产引用禁止硬删 |
| Current states | enabled/disabled |
| Expected terms | 数据源;Candidate Enterprise Capability |
| Current terms | 数据与集成 |
| Visual difference | Source composition vs inspected Figma: 缺四指标/主列表+右详情/自动能力与反向引用; browser pixel QA pending |
| Functional difference | 通用停用未先Impact，缺发现、连接、弃用与删除保护呈现 |
| Severity | High |
| Required fix | 专用资源工作区含候选发现/影响弹层，公开Service守护生命周期 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I02 导入API与能力发现 · 36:180](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-180)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/data-sources |
| Feature | Import API candidates modal |
| Frozen rule | §5.4,§5.6 |
| Expected CTA | 关闭; 取消; 保存Candidate Contract(原生注释:保存候选能力) |
| Current CTA | 通用保存数据源 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 解析OpenAPI得到Query/Action/Event candidates；写入需确认，来源需验证，默认无业务关联 |
| Current states | 仅选择REST API+endpoint |
| Expected terms | Candidate Contract |
| Current terms | REST API |
| Visual difference | Source composition vs inspected Figma: 缺候选能力表/状态与独立接入说明; browser pixel QA pending |
| Functional difference | 无API导入发现体验；现模型不能表示Event capability |
| Severity | High |
| Required fix | Mock Repository返回候选契约，专用确认流程，不自动授权或绑定Business |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I04 添加数据库 · 52:246](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=52-246)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/data-sources |
| Feature | Add database modal |
| Frozen rule | §5.4,§5.6 |
| Expected CTA | 关闭; 取消; 保存数据源 |
| Current CTA | 关闭; 取消; 保存 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 只读schema发现范围；Credential Reference；TEST/PROD；Candidate非Published |
| Current states | PostgreSQL/REST选项+endpoint/credential_ref/env；enabled立即 |
| Expected terms | Candidate Enterprise Capability;只读发现 |
| Current terms | enabled |
| Visual difference | Source composition vs inspected Figma: 缺host/port/database/discovery scope/只读说明; browser pixel QA pending |
| Functional difference | 无结构发现Candidate状态；没有global资源自动业务关联(正确) |
| Severity | High |
| Required fix | 数据库专用字段和候选发现流程，凭据只引用不收真实凭据 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I05 数据库结构与能力确认 · 101:1023](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=101-1023)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/data-sources/:id |
| Feature | Schema discovery/candidate review |
| Frozen rule | §5.4,§5.6 |
| Expected CTA | 重新扫描结构; 编辑字段映射; 测试只读查询; 提交2项Candidate Review |
| Current CTA | 编辑契约; 验证契约; 通用字段显示 |
| Expected tabs | 数据源/能力目录 |
| Current tabs | Contract/Provider Binding/Lineage Impact |
| Expected states | schema→fields/types/constraints/sensitivity→candidate，关联业务0 |
| Current states | enabled+任意字段 |
| Expected terms | Candidate Review |
| Current terms | 能力与字段契约 |
| Visual difference | Source composition vs inspected Figma: 缺schema树、字段表、关系、标准输出、右候选栏; browser pixel QA pending |
| Functional difference | 没有schema/candidate模型，测试只检查endpoint，不进行Mock发现 |
| Severity | High |
| Required fix | 专用schema discovery ViewModel与Mock候选Repository，映射验证再review |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 44 资源中心 · 能力与契约 · 268:1171

#### [I06 能力契约与字段映射 · 101:1325](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=101-1325)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/capabilities/:id |
| Feature | Enterprise Query mapping/contract |
| Frozen rule | §5.6 |
| Expected CTA | 返回结构发现; 预览转换结果; 运行映射验证; 保存契约草稿 |
| Current CTA | 编辑契约; 验证契约; 发布版本 |
| Expected tabs | 数据源/能力目录 |
| Current tabs | Contract/Provider Binding/Lineage Impact |
| Expected states | Candidate输入/原样本/字段映射/预览/拒绝用例；失败禁用，Review/Test/Publish后Business显式Binding |
| Current states | Draft；校验字符串input/output/provider后可publish |
| Expected terms | Enterprise Capability Contract;Candidate |
| Current terms | 能力与字段契约;scope enterprise/business |
| Visual difference | Source composition vs inspected Figma: 缺三栏字段映射/输出/测试案例；简单dl; browser pixel QA pending |
| Functional difference | 无转换映射或拒绝用例；混合enterprise/business scope可直接发布 |
| Severity | Critical |
| Required fix | Enterprise-only契约编辑器及候选验证状态，禁止通过此入口创建/发布Business Capability |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I08 集成能力目录与验证 · 131:1687](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=131-1687)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/capabilities |
| Feature | Enterprise Capability registry |
| Frozen rule | §5.4,§5.6 |
| Expected CTA | 导入API文档; 解析数据库结构; 配置事件回调; 编辑动作输入输出映射; 运行模拟契约测试; 查看停用/删除影响 |
| Current CTA | 新增能力与契约; 编辑; 停用/新修订; 详情; 依赖影响; 刷新 |
| Expected tabs | 数据源/能力目录 |
| Current tabs | 无 |
| Expected states | Query/Action/Event Enterprise；Candidate/验证/Published/Deprecated；Business显式Binding |
| Current states | 混合business与enterprise；Query/Action仅两类；Draft/Published |
| Expected terms | Enterprise Capability Registry |
| Current terms | Enterprise Capability、Business Capability 与 Provider Binding |
| Visual difference | Source composition vs inspected Figma: 缺侧详情、标准输入输出/动作边界、三种发现入口; browser pixel QA pending |
| Functional difference | 通用新增包含business scope，绕开BusinessDefinition来源发布；没有Event类型与完整验证 |
| Severity | Critical |
| Required fix | 分离Enterprise目录和PublishedBusinessCapability；恢复正式CTA/事件/来源和验证流程 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I09 API动作输入输出映射 · 138:636](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=138-636)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/capabilities/:id |
| Feature | Enterprise Action mapping |
| Frozen rule | §5.6,§5.9 |
| Expected CTA | 返回能力目录; 预览转换结果; 运行映射验证; 保存契约草稿 |
| Current CTA | 编辑契约; 验证契约; 发布版本 |
| Expected tabs | 数据源/能力目录 |
| Current tabs | Contract/Provider Binding/Lineage Impact |
| Expected states | Candidate v2草稿不改生产v1；幂等键/已审批引用；缺字段失败、未知外部状态人工核查 |
| Current states | input/output自由字符串；无versioned mapping evidence |
| Expected terms | Candidate v2;Enterprise Capability |
| Current terms | Draft |
| Visual difference | Source composition vs inspected Figma: 缺三栏映射与测试用例/请求响应示例; browser pixel QA pending |
| Functional difference | 任意provider字段存在即准publish，缺失参数/未知状态无Mock验证 |
| Severity | High |
| Required fix | 公开Mapping验证服务+契约草稿，不将测试通过当生产授权 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I14 Generic Plugin Registry · 375:26](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=375-26)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/plugins |
| Feature | Generic Plugin Registry |
| Frozen rule | §5.4,§5.14 |
| Expected CTA | 设计沿用I08按钮:编辑动作输入输出映射; 运行模拟契约测试; 查看停用与删除影响; 导入API文档; 解析数据库结构; 配置事件回调 |
| Current CTA | 新增Generic Plugin Registry; 详情; 编辑; 停用/新修订; 依赖影响 |
| Expected tabs | Plugin/版本 |
| Current tabs | 列表无；详情Contract/Provider Binding/Lineage Impact |
| Expected states | Installed→Security Review→Enabled→BusinessBinding；锁PluginVersion/ConfigSnapshot；TEST/PROD分离；默认最小权限 |
| Current states | 初始enabled；仅version/type/contract/credential_ref |
| Expected terms | Installed;Security Review;Enabled;Business Binding |
| Current terms | enabled;Generic Plugin |
| Visual difference | Source composition vs inspected Figma: 缺生命周期表列、Manifest/Configuration、版本/安全与BusinessBinding侧栏; browser pixel QA pending |
| Functional difference | 直接enabled跳过review；未建ConfigSnapshot/network/compatibility；通用校验对plugin无实质校验 |
| Severity | High |
| Required fix | Plugin专用ViewModel和Mock生命周期；按主审对复制旧CTA的判定呈现，不自行新增核心入口 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 45 资源中心 · 事件接入 · 268:1172

#### [I07 事件回调与实例关联 · 109:540](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=109-540)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/events |
| Feature | Event setup modal |
| Frozen rule | §5.4,§5.6,§5.9 |
| Expected CTA | 关闭; 取消; 保存事件配置 |
| Current CTA | 新增事件接入; 保存; 编辑; 停用; 详情; 依赖影响 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | External Event contract:source,callback,credential,idempotencyId,correlation,ordering/timeout；duplicate ignored，bad signature/unknown instance隔离 |
| Current states | source,event_type,correlation,signature_ref；initialenabled |
| Expected terms | External Event Capability;隔离队列 |
| Current terms | 事件接入;enabled |
| Visual difference | Source composition vs inspected Figma: 正式弹层被新增列表+通用编辑替代，缺幂等/顺序/超时字段; browser pixel QA pending |
| Functional difference | 不能展示已冻结事件契约与失败隔离语义 |
| Severity | High |
| Required fix | Event专用配置弹层服务+模拟校验结果，禁止真实接收生产事件 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 46 资源中心 · 依赖影响 · 268:1173

#### [I03 删除资源影响 · 36:181](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-181)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/dependencies |
| Feature | Referenced resource impact modal |
| Frozen rule | §5.6,§5.13 |
| Expected CTA | 关闭; 取消; 查看替换方案; 删除(生产引用禁用) |
| Current CTA | 仅资源选择，引用表 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 有生产/实例引用禁止删除；Deprecated只禁新Binding；Disable安全阻断另分析 |
| Current states | 只列直接引用；service.remove未查instances/plugins/documents等 |
| Expected terms | Deprecated≠Disabled≠Delete |
| Current terms | Dependency Impact & Lineage |
| Visual difference | Source composition vs inspected Figma: Modal被独立页面替代，缺指标、直接/间接引用和保护说明; browser pixel QA pending |
| Functional difference | 不支持实例/传递依赖引用；没有可审计的弃用/删除与impact snapshot |
| Severity | High |
| Required fix | 资源详情内Impact弹层；服务二次引用校验；区别Deprecated/Disabled |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I11 数据源弃用确认 · 147:954](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-954)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/dependencies |
| Feature | Deprecation confirmation |
| Frozen rule | §5.6,§5.13 |
| Expected CTA | 确认标记弃用; 返回影响分析 |
| Current CTA | Catalog停用直接setStatus |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 禁新Binding但既有实例/部署继续；记录弃用原因与替代资源 |
| Current states | disabled阻断无单独deprecated |
| Expected terms | 弃用;Deprecated |
| Current terms | 停用;disabled |
| Visual difference | Source composition vs inspected Figma: 正式确认弹层缺失; browser pixel QA pending |
| Functional difference | 弃用/停用被混为一条通用状态操作 |
| Severity | High |
| Required fix | 独立deprecate command与影响确认，保留运行引用 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I12 无依赖资源删除确认 · 147:968](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-968)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/dependencies |
| Feature | Unreferenced test connection delete |
| Frozen rule | §5.6,§5.13 |
| Expected CTA | 确认删除测试配置; 取消 |
| Current CTA | 无删除UI |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 二次验证0业务/部署/运行实例引用；仅删连接配置不删外部DB/共享凭据 |
| Current states | remove服务存在但引用检查范围不全 |
| Expected terms | 删除测试配置 |
| Current terms | 无 |
| Visual difference | Source composition vs inspected Figma: 正式删除确认缺失; browser pixel QA pending |
| Functional difference | 完全缺少无依赖删除体验；不能用现有不完全remove当验收 |
| Severity | High |
| Required fix | 限定Mock连接删除服务二次验证；完整引用类型防护，明确不删外部系统 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I13 数据结构变化影响 · 147:982](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-982)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/dependencies |
| Feature | Schema change impact modal |
| Frozen rule | §5.6,§5.9 |
| Expected CTA | 修复字段映射; 查看受影响业务 |
| Current CTA | 只读直接依赖表 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | schema变动令映射失效；保留旧契约，重Review/Test/Publish；不伪造缺失字段 |
| Current states | 无schema变化状态 |
| Expected terms | Candidate Contract;Schema变化 |
| Current terms | 无 |
| Visual difference | Source composition vs inspected Figma: 缺变化说明/受影响输出/修复操作; browser pixel QA pending |
| Functional difference | 无映射失效、失败证据或重新验证流程 |
| Severity | High |
| Required fix | 版本化schema-change影响ViewModel+候选修复路径 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [I15 Asset Registry & Lineage · 375:219](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=375-219)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /resources/assets |
| Feature | Asset Registry & Lineage |
| Frozen rule | §5.2,§5.6,§5.13 |
| Expected CTA | 设计沿用I08按钮:编辑动作输入输出映射; 运行模拟契约测试; 查看停用与删除影响; 导入API文档; 解析数据库结构; 配置事件回调 |
| Current CTA | 新增Asset Registry & Lineage; 新修订; 详情; 依赖影响 |
| Expected tabs | Assets/Dependency |
| Current tabs | 列表无；详情Contract/Provider Binding/Lineage Impact |
| Expected states | 稳定AssetId/Type/Owner/Version/Lifecycle/Dependents；直接+下游依赖；升级仅建议；derive独立生命周期 |
| Current states | 可手工创建Published资产；仅version/owner/lineage文本 |
| Expected terms | Asset Registry;Dependency Graph;Lineage |
| Current terms | Asset Registry & Lineage;lineage string |
| Visual difference | Source composition vs inspected Figma: 缺资产类型/依赖图细节/选中侧栏与生命周期治理; browser pixel QA pending |
| Functional difference | 资产注册变成手工任意Published CRUD；lineage不是实际依赖图 |
| Severity | High |
| Required fix | 只读聚合资产与真实Mock引用；移除invented create，治理通过owner资源服务 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 50 测试评估 · 调试与用例 · 268:1174

#### [T01 调试与测试 · 9:6](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-6)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /testing |
| Feature | Debug/testing workspace |
| Frozen rule | §5.3,§5.9,§5.13,§5.14 |
| Expected CTA | 新建用例; 运行回归测试; 确认提交; 修改信息; 查看阻断项 |
| Current CTA | 新建用例; 运行回归测试; 运行当前用例; 修改用例; 模拟执行异常; 查看部署 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 六指标含BLOCKED/能力覆盖/流程覆盖；测试列表+会话表单+逐步Trace；关键失败阻断ProductionReady |
| Current states | 四指标含待运行；输入textarea/expected/actual；全量通过→ProductionReady Ready |
| Expected terms | Test Ready;Production Ready Gate;BLOCKED |
| Current terms | Ready;待运行 |
| Visual difference | Source composition vs inspected Figma: 缺会话动态表单/六指标/按运行聚合历史；Trace仅3步Mock; browser pixel QA pending |
| Functional difference | 未记录关键断言/权限模拟/依赖快照；所有测试all-pass误展示ProductionReady而非TestReady |
| Severity | High |
| Required fix | 候选版本/快照范围内run结果和deterministic assertions，Restore正式CTA与Gate展示 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [T03 新建测试用例 · 143:873](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=143-873)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /testing |
| Feature | Create test-case modal |
| Frozen rule | §5.3,§5.13 |
| Expected CTA | 关闭; 取消; 保存并运行用例 |
| Current CTA | 关闭; 取消; 保存 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 目标候选版本/节点/模拟身份/输入前置条件/预期权限/副作用/Mock环境 |
| Current states | name/description/agent自由文本/input/expected |
| Expected terms | Deterministic Assertion;Simulation/Mock |
| Current terms | 测试输入;预期结果 |
| Visual difference | Source composition vs inspected Figma: 缺正式七字段与Critical FAIL门禁说明; browser pixel QA pending |
| Functional difference | 保存不运行；无权限结果/副作用断言，Published-only target限制不符candidate design |
| Severity | High |
| Required fix | 专用用例契约与表单，通过公共Service保存并运行，不实现真实权限引擎 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [T06 Mock对话参数修改 · 172:1153](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=172-1153)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /testing |
| Feature | Mock interaction parameter modal |
| Frozen rule | §5.9,§5.14 |
| Expected CTA | 关闭; 取消; 应用测试参数 |
| Current CTA | 修改用例→保存; textarea直接改输入 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 只读测试用例/模拟身份/计算总额/Mock target；编辑动态业务输入；仅写当前测试 |
| Current states | 可编辑整个用例agent/input/expected |
| Expected terms | Mock对话参数 |
| Current terms | 修改用例 |
| Visual difference | Source composition vs inspected Figma: 缺动态字段表单与只读身份/目标; browser pixel QA pending |
| Functional difference | 混淆用例定义与本次模拟参数；没有作用域保护 |
| Severity | High |
| Required fix | Mock参数modal通过InteractionSchema渲染，锁身份/目标/派生值，不写真实用户申请 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 51 测试评估 · 回归测试 · 268:1175

#### [T02 回归通过状态 · 39:312](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=39-312)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /testing/regression |
| Feature | Regression passed state |
| Frozen rule | §5.3,§5.13 |
| Expected CTA | 新建用例; 运行回归测试; 确认提交; 修改信息; 进入发布检查 |
| Current CTA | 新建用例; 运行回归测试; 运行当前用例; 修改用例; 查看部署 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 全部Critical及完整路径通过→TestReady；Production仍需PROD binding/precheck |
| Current states | data.rows.every通过→Production Ready Gate Ready |
| Expected terms | Test Ready PASS;Production Ready仍需预检 |
| Current terms | Ready |
| Visual difference | Source composition vs inspected Figma: 缺六指标、回归run历史、发布检查CTA; browser pixel QA pending |
| Functional difference | 全局tests不按候选version/snapshot限定；Test/Production readiness混淆 |
| Severity | High |
| Required fix | 按版本运行记录计算TestReady，ProductionGate交给发布预检 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [T04 回归测试运行中 · 147:911](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-911)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /testing/regression |
| Feature | Regression running modal |
| Frozen rule | §5.3,§5.13 |
| Expected CTA | 查看通过示例; 查看失败与阻断 |
| Current CTA | 按钮busy无过程modal |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 锁候选Version/DependencySnapshot；进度计数；运行/timeout/BLOCKED都不通过 |
| Current states | for循环同步await，完成才reload |
| Expected terms | Simulation/Mock;BLOCKED |
| Current terms | 模拟执行异常 |
| Visual difference | Source composition vs inspected Figma: 缺运行弹层/进度/上下文身份/失败分支; browser pixel QA pending |
| Functional difference | 无run级别快照/进度/timeout/blocked状态 |
| Severity | High |
| Required fix | Mock TestRun公共契约驱动运行modal与结果，不用UI伪造通过 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |

#### [T05 测试失败详情 · 147:925](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-925)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /testing/regression |
| Feature | Critical failure detail modal |
| Frozen rule | §5.3,§5.9,§5.13 |
| Expected CTA | 打开权限矩阵; 重新运行测试 |
| Current CTA | 运行当前用例; 查看部署 |
| Expected tabs | 无 |
| Current tabs | 无 |
| Expected states | 预期DENY/无写入与实际错误ALLOW；关键fail阻断；关联版本；修复再同版本重跑 |
| Current states | 字符串expected vs keyword mock actual |
| Expected terms | Critical Permission FAIL;Production blocked |
| Current terms | 失败 |
| Visual difference | Source composition vs inspected Figma: 缺具体断言证据、阻断说明/目标版本/恢复入口; browser pixel QA pending |
| Functional difference | 没有CriticalTest分类与安全副作用断言；只用关键字答复测试不足 |
| Severity | High |
| Required fix | 结构化Mock assertion/evidence与失败详情；权限矩阵只读跳转，不开始S1-03 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | AUDITED_DIFFERENCES_UNFIXED |


### 60 发布与运行 · 部署管理 · 268:1176

#### [P01 发布与运行 · 9:7](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-7)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 回滚版本; 创建发布; 全部环境; 查看业务实例; 升级; 暂停; 回滚 |
| Current CTA | 回滚版本 (navigates channels); 创建发布; 查看业务实例; 晋级 PROD; 暂停/恢复; 版本/依赖快照; 部署至 TEST; 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Deployment list/detail; environment filter; running/paused; metrics/channels/incidents |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | High: rollback CTA wrong destination; upgrade/preflight replaced by direct promotion; right side channel-request table replaced with links; current instance table lacks instance ID/current node. |
| Functional difference | High: rollback CTA wrong destination; upgrade/preflight replaced by direct promotion; right side channel-request table replaced with links; current instance table lacks instance ID/current node. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P01 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P02 发布前检查 · 36:184](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-184)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 关闭; 取消; 确认发布 |
| Current CTA | 回滚版本 (navigates channels); 创建发布; 查看业务实例; 晋级 PROD; 暂停/恢复; 版本/依赖快照; 部署至 TEST; 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Preflight pass plus candidate revisions and impact acknowledgement; no override of blocker |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | High: only generic promotion alert/confirm; no permissions/resources/knowledge/model/test checklist or explicit impact checkbox. |
| Functional difference | High: only generic promotion alert/confirm; no permissions/resources/knowledge/model/test checklist or explicit impact checkbox. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P02 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P04 发布成功 · 36:185](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-185)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 关闭; 查看运行页面; 打开用户端 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 查看业务实例 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 / 部署至 TEST / 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Published result with stable access URLs, bound channels and rollback target |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | Medium: no publish-success modal with stable entry URLs/channels/rollback target. |
| Functional difference | Medium: no publish-success modal with stable entry URLs/channels/rollback target. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal P04 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P09 部署模型策略覆盖 · 139:797](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=139-797)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 关闭; 取消; 验证配置; 保存覆盖草稿 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 查看业务实例 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 / 部署至 TEST / 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Deployment override draft; inherited data location/fallback disabled; changes require revalidation |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | High: deployment policy override form absent. |
| Functional difference | High: deployment policy override form absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P09 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P11 正在发布新版本 · 142:770](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-770)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 查看发布成功示例; 查看发布失败示例 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 查看业务实例 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 / 部署至 TEST / 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Publishing; old stable version serves until health/channel switch succeeds |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | Medium: no explicit publishing state with original stable route retained. |
| Functional difference | Medium: no explicit publishing state with original stable route retained. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal P11 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P12 发布失败可恢复 · 142:785](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-785)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 返回候选版本; 重新预检 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 查看业务实例 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 / 部署至 TEST / 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Failed health gate; original version unchanged; recover/re-preflight |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | High: recoverable failed publish state and re-preflight path absent. |
| Functional difference | High: recoverable failed publish state and re-preflight path absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P12 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P13 发布预检阻断 · 142:800](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-800)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 补齐资源与测试; 返回版本差异 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 查看业务实例 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 / 部署至 TEST / 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Preflight blocked; failed dependency/test reasons; cannot confirm away |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | High: preflight blocker details/dependency resolution state absent. |
| Functional difference | High: preflight blocker details/dependency resolution state absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P13 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P14 暂停接收新请求 · 142:815](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-815)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 确认暂停示例; 取消 |
| Current CTA | 回滚版本 (navigates channels); 创建发布; 查看业务实例; 晋级 PROD; 暂停/恢复; 版本/依赖快照; 部署至 TEST; 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Pause confirmation preserving existing tasks/events, requiring reason |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | Medium: pause confirmation lacks reason and complete existing-instance/callback-preservation scope. |
| Functional difference | Medium: pause confirmation lacks reason and complete existing-instance/callback-preservation scope. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal P14 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P15 部署已暂停 · 142:830](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-830)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 恢复服务示例; 查看运行页面 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 查看业务实例 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 / 部署至 TEST / 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Paused new requests; existing workflow/callbacks retained; verify before restore |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | Medium: no dedicated paused result state or restore health/dep checks. |
| Functional difference | Medium: no dedicated paused result state or restore health/dep checks. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal P15 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P17 选择发布版本与环境 · 152:1204](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=152-1204)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases |
| Feature | Deployment/preflight/release / modal-state |
| Frozen rule | Immutable AgentVersion → Deployment → ChannelBinding; TEST→PROD same version |
| Expected CTA | 关闭; 取消; 比较版本并预检 |
| Current CTA | 回滚版本 (navigates channels); 创建发布; 查看业务实例; 晋级 PROD; 暂停/恢复; 版本/依赖快照; 部署至 TEST; 确认晋级/变更 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Select immutable tested version/environment/channel/audience; revision-sensitive preflight |
| Current states | 运行中; 已暂停; generic error |
| Expected terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Current terms | Agent Version; Deployment; Channel Binding; TEST; PROD |
| Visual difference | High: modal only picks Agent then deploys TEST; missing candidate/environment/channel/current-version/audience/preflight fields. |
| Functional difference | High: modal only picks Agent then deploys TEST; missing candidate/environment/channel/current-version/audience/preflight fields. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P17 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 61 发布与运行 · 版本与回滚 · 268:1177

#### [P03 版本对比与发布候选 · 131:612](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=131-612)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/versions |
| Feature | Version comparison/rollback |
| Frozen rule | Rollback routes future requests; no undo of business facts |
| Expected CTA | 运行发布预检; 查看回滚范围; 查看全部验证通过示例; 配置发布渠道 |
| Current CTA | 回滚版本 (navigates channels); 创建发布; 晋级 PROD; 暂停/恢复; 版本/依赖快照 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Current vs candidate versions/dependencies; blockers and impact scope; fixed existing instances |
| Current states | same deployment list as P01; no diff/rollback result |
| Expected terms | immutable Agent Version; Deployment; Dependency Snapshot; rollback route |
| Current terms | immutable Agent Version; Deployment; Dependency Snapshot; rollback route |
| Visual difference | High: versions route reuses deployment list instead of candidate diff/validation blocks. |
| Functional difference | High: versions route reuses deployment list instead of candidate diff/validation blocks. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P03 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P10 回滚版本确认 · 142:755](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-755)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/versions |
| Feature | Version comparison/rollback / modal-state |
| Frozen rule | Rollback routes future requests; no undo of business facts |
| Expected CTA | 确认回滚示例; 取消 |
| Current CTA | 回滚版本 (navigates channels); 创建发布; 晋级 PROD; 暂停/恢复; 版本/依赖快照 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Rollback confirmation; switch future request route; compatibility/health; no fact undo |
| Current states | same deployment list as P01; no diff/rollback result |
| Expected terms | immutable Agent Version; Deployment; Dependency Snapshot; rollback route |
| Current terms | immutable Agent Version; Deployment; Dependency Snapshot; rollback route |
| Visual difference | High: header opens channels; no version rollback scope confirmation. |
| Functional difference | High: header opens channels; no version rollback scope confirmation. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P10 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P16 已回滚至稳定版本 · 142:844](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-844)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/versions |
| Feature | Version comparison/rollback / modal-state |
| Frozen rule | Rollback routes future requests; no undo of business facts |
| Expected CTA | 查看运行页面; 查看审计 |
| Current CTA | No corresponding designed modal/state; owner UI: 回滚版本 (navigates channels) / 创建发布 / 晋级 PROD / 暂停/恢复 / 版本/依赖快照 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Rollback success; stable entry/version; historical facts unchanged; audit |
| Current states | same deployment list as P01; no diff/rollback result |
| Expected terms | immutable Agent Version; Deployment; Dependency Snapshot; rollback route |
| Current terms | immutable Agent Version; Deployment; Dependency Snapshot; rollback route |
| Visual difference | Medium: no rollback result + audit navigation. |
| Functional difference | Medium: no rollback result + audit navigation. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal P16 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 62 发布与运行 · 渠道配置 · 268:1178

#### [P05 渠道配置中心 · 131:912](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=131-912)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/channels |
| Feature | Channel configuration |
| Frozen rule | Channel binds Deployment; Conversation/Capability API separate |
| Expected CTA | 配置企业微信; 配置飞书; 配置API渠道; 预览 Web / H5 用户端; 运行渠道连接验证; 管理渠道身份映射 |
| Current CTA | 新增渠道; 配置; 切换 / 回滚; 停用/启用; 确认切换; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Provider table and selected provider validation; Web/H5 same entry; draft != production |
| Current states | enabled; disabled; generic edit/binding modal |
| Expected terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Current terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Visual difference | High: invented 新增渠道 and generic lifecycle buttons; expected named provider cards/config actions, channel validation/identity mapping missing. |
| Functional difference | High: invented 新增渠道 and generic lifecycle buttons; expected named provider cards/config actions, channel validation/identity mapping missing. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P05 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P06 企业微信渠道配置 · 139:662](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=139-662)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/channels |
| Feature | Channel configuration / modal-state |
| Frozen rule | Channel binds Deployment; Conversation/Capability API separate |
| Expected CTA | 关闭; 取消; 验证配置; 保存渠道草稿 |
| Current CTA | 新增渠道; 配置; 切换 / 回滚; 停用/启用; 确认切换; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | WeCom draft configuration, trusted enterprise and signature/message/identity verification |
| Current states | enabled; disabled; generic edit/binding modal |
| Expected terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Current terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Visual difference | High: generic editor does not expose full trusted enterprise ID, verification token/key, callback/allowed identity fields. |
| Functional difference | High: generic editor does not expose full trusted enterprise ID, verification token/key, callback/allowed identity fields. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P06 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P07 飞书渠道配置 · 139:707](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=139-707)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/channels |
| Feature | Channel configuration / modal-state |
| Frozen rule | Channel binds Deployment; Conversation/Capability API separate |
| Expected CTA | 关闭; 取消; 验证配置; 保存渠道草稿 |
| Current CTA | 新增渠道; 配置; 切换 / 回滚; 停用/启用; 确认切换; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Feishu draft configuration, callback verification, scopes and conflict handling |
| Current states | enabled; disabled; generic edit/binding modal |
| Expected terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Current terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Visual difference | High: generic editor does not expose full app/secret/token/key/callback/event scope and mapping fields. |
| Functional difference | High: generic editor does not expose full app/secret/token/key/callback/event scope and mapping fields. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P07 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [P08 API渠道与服务身份 · 139:752](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=139-752)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /releases/channels |
| Feature | Channel configuration / modal-state |
| Frozen rule | Channel binds Deployment; Conversation/Capability API separate |
| Expected CTA | 关闭; 取消; 验证配置; 保存API渠道 |
| Current CTA | 新增渠道; 配置; 切换 / 回滚; 停用/启用; 确认切换; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Conversation API channel/service identity; separate capability exposure; scopes/rate/env/credential |
| Current states | enabled; disabled; generic edit/binding modal |
| Expected terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Current terms | Channel Binding; Deployment; Conversation API; Business Capability API; Service Identity |
| Visual difference | High: generic editor lacks service identity, separate allowed capabilities, auth/rate/source/environment scope. |
| Functional difference | High: generic editor lacks service identity, separate allowed capabilities, auth/rate/source/environment scope. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal P08 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 63 发布与运行 · 业务实例 · 268:1179

#### [R01 业务实例详情 · 28:795](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-795)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 查看相关记录; 催办; 处理待办; 查看运行流程; 查看技术 Trace; 去处理当前任务 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Waiting manager approval; current task/actor; immutable instance version |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: wrong tabs and generic task routes replace formal overview/task/event/linked-record flow; missing remind and contextual audit; instance workflow is sourced from mutable Business. |
| Functional difference | High: wrong tabs and generic task routes replace formal overview/task/event/linked-record flow; missing remind and contextual audit; instance workflow is sourced from mutable Business. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R01 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R04 审批通过 · 等待ERP回传 · 130:594](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=130-594)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 查看相关记录; 催办; 检查回调并恢复; 查看运行流程; 查看技术 Trace; 检查回调并恢复 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Approval completed; integration WAITING_EXTERNAL; ERP request not yet external result |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: waiting external result still displays generic task CTA; no callback verification/recovery workspace. |
| Functional difference | High: waiting external result still displays generic task CTA; no callback verification/recovery workspace. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R04 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R05 外部回调验证与恢复 · 131:1212](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=131-1212)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 返回当前业务实例; 应用有效回调并继续; 重复 / 乱序示例; 签名错误示例 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Source/signature/time/idempotency/correlation/order/state validation; valid callback applied once |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: callback verification/recovery workspace and its six-step validation/idempotency evidence are absent. |
| Functional difference | High: callback verification/recovery workspace and its six-step validation/idempotency evidence are absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R05 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R06 业务完成与外部结果 · 140:706](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=140-706)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 查看相关记录; 任务已完成 [disabled]; 查看回调证据; 查看运行流程; 查看技术 Trace; 查看回调证据 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Business complete after valid external result; no pending task; evidence link |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: completed instance still shows active task actions; callback evidence state absent. |
| Functional difference | High: completed instance still shows active task actions; callback evidence state absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R06 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R07 申请已驳回 · 130:776](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=130-776)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 查看相关记录; 任务已结束; 任务已结束; 查看运行流程; 查看技术 Trace; 任务已结束 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Rejected terminal business/workflow; task controls disabled; no ERP write |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: rejected terminal state still exposes active task actions; disabled terminal presentation absent. |
| Functional difference | High: rejected terminal state still exposes active task actions; disabled terminal presentation absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R07 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R08 等待申请人补录 · 130:960](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=130-960)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 查看相关记录; 催办; 填写补录资料; 查看运行流程; 查看技术 Trace; 填写补录资料 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Await applicant supplement; original application retained; rejoin same approval |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: no applicant-specific supplement entry; generic processing CTA ignores waiting-supplement state. |
| Functional difference | High: no applicant-specific supplement entry; generic processing CTA ignores waiting-supplement state. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R08 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R13 异常回调隔离 · 142:740](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-740)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance / modal-state |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 返回验证有效事件; 查看审计 |
| Current CTA | No corresponding designed modal/state; owner UI: 处理待办 / 去处理当前任务 / 查看技术 Trace |
| Expected tabs |  |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Duplicate/out-of-order/invalid-signature isolated; business unchanged |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: no isolated callback result state; duplicates/order/signature failures cannot be inspected from instance. |
| Functional difference | High: no isolated callback result state; duplicates/order/signature failures cannot be inspected from instance. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R13 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R14 运行流程只读视图 · 173:1140](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=173-1140)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/:id |
| Feature | Runtime instance |
| Frozen rule | Four separate states; immutable runtime definition; completed/rejected states fail closed |
| Expected CTA | 查看技术执行链; 查看原业务实例 |
| Current CTA | 处理待办; 去处理当前任务; 查看技术 Trace |
| Expected tabs | 概览; 运行流程; 任务; 事件; 关联记录 |
| Current tabs | Business Timeline; Technical Trace; Audit Log; 运行流程 |
| Expected states | Read-only fixed-version Workflow Runtime projection; no approve/remind actions |
| Current states | instance.status; task.status; generic timeline; live Business BPMN |
| Expected terms | Business Status; Workflow State; Task Status; Integration Status; Business Version |
| Current terms | 业务状态; Business Timeline; Technical Trace; Audit Log |
| Visual difference | High: live Business BPMN viewer replaces fixed-version vertical runtime projection and retains actionable task header. |
| Functional difference | High: live Business BPMN viewer replaces fixed-version vertical runtime projection and retains actionable task header. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R14 composition/state through frontend Contract/Repository/Service only. Use fixed instance snapshot and no editable/live-Business flow source.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 64 发布与运行 · 待办审批 · 268:1180

#### [R02 处理审批任务 · 36:186](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-186)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/approvals (task Modal); /runtime/:id |
| Feature | Task approval/supplement / modal-state |
| Frozen rule | Task ownership and state recheck; no self-approval; reasoned reject/return; same instance |
| Expected CTA | 关闭; 返回业务详情; 审批通过; 审批驳回; 查看独立有权审批示例 |
| Current CTA | No corresponding designed modal/state; owner UI: 确认通过 / 拒绝 / 退回补录 / 提交补录 / 查看实例 |
| Expected tabs |  |
| Current tabs | 待处理; 待补录; 已完成; 全部 |
| Expected states | Current actor denied (self/unassigned); admin != approval; disabled decisions |
| Current states | 待处理; 待补录; 已完成; generic notice |
| Expected terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Current terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Visual difference | High: denied/self-approval task state absent; generic task modal shows all decisions. |
| Functional difference | High: denied/self-approval task state absent; generic task modal shows all decisions. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R02 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R03 有权审批 · 正常路径 · 129:589](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=129-589)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/approvals (task Modal); /runtime/:id |
| Feature | Task approval/supplement / modal-state |
| Frozen rule | Task ownership and state recheck; no self-approval; reasoned reject/return; same instance |
| Expected CTA | 审批通过; 驳回申请; 退回补录; 关闭 |
| Current CTA | 确认通过; 拒绝; 退回补录; 提交补录; 查看实例 |
| Expected tabs |  |
| Current tabs | 待处理; 待补录; 已完成; 全部 |
| Expected states | Independent authorized actor; reason <=500; reject/return separate confirmations |
| Current states | 待处理; 待补录; 已完成; generic notice |
| Expected terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Current terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Visual difference | High: current MyWork has one generic task modal; rejects/returns bypass formal confirmation; independent authorized-actor context not represented. |
| Functional difference | High: current MyWork has one generic task modal; rejects/returns bypass formal confirmation; independent authorized-actor context not represented. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R03 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R09 申请人补录资料 · 143:732](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=143-732)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/approvals (task Modal); /runtime/:id |
| Feature | Task approval/supplement / modal-state |
| Frozen rule | Task ownership and state recheck; no self-approval; reasoned reject/return; same instance |
| Expected CTA | 关闭; 取消; 校验并重新提交 |
| Current CTA | 确认通过; 拒绝; 退回补录; 提交补录; 查看实例 |
| Expected tabs |  |
| Current tabs | 待处理; 待补录; 已完成; 全部 |
| Expected states | Only requested supplement fields mutable; original amount/items readonly; validate/rejoin approval |
| Current states | 待处理; 待补录; 已完成; generic notice |
| Expected terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Current terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Visual difference | High: generic free-text supplement replaces typed requested fields/read-only original values and validation. |
| Functional difference | High: generic free-text supplement replaces typed requested fields/read-only original values and validation. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R09 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R11 驳回申请确认 · 142:712](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-712)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/approvals (task Modal); /runtime/:id |
| Feature | Task approval/supplement / modal-state |
| Frozen rule | Task ownership and state recheck; no self-approval; reasoned reject/return; same instance |
| Expected CTA | 确认驳回; 返回审批 |
| Current CTA | No corresponding designed modal/state; owner UI: 确认通过 / 拒绝 / 退回补录 / 提交补录 / 查看实例 |
| Expected tabs |  |
| Current tabs | 待处理; 待补录; 已完成; 全部 |
| Expected states | Rejection confirmation with reason; recheck task/permission/version; no external write |
| Current states | 待处理; 待补录; 已完成; generic notice |
| Expected terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Current terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Visual difference | High: rejection applies immediately without scoped confirmation/reason revision and current-task recheck. |
| Functional difference | High: rejection applies immediately without scoped confirmation/reason revision and current-task recheck. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R11 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [R12 退回资料补录确认 · 142:726](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=142-726)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/approvals (task Modal); /runtime/:id |
| Feature | Task approval/supplement / modal-state |
| Frozen rule | Task ownership and state recheck; no self-approval; reasoned reject/return; same instance |
| Expected CTA | 确认退回补录; 返回审批 |
| Current CTA | No corresponding designed modal/state; owner UI: 确认通过 / 拒绝 / 退回补录 / 提交补录 / 查看实例 |
| Expected tabs |  |
| Current tabs | 待处理; 待补录; 已完成; 全部 |
| Expected states | Return-for-supplement confirmation; pause approval; preserve data/version; cannot skip approval |
| Current states | 待处理; 待补录; 已完成; generic notice |
| Expected terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Current terms | Human Task; Task ownership; Business Permission; same Business Instance |
| Visual difference | High: no return-confirmation step; current returned decision writes immediately. |
| Functional difference | High: no return-confirmation step; current returned decision writes immediately. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R12 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 65 发布与运行 · 执行链与异常 · 268:1181

#### [R10 技术执行链与异常 · 131:1391](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=131-1391)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /runtime/traces |
| Feature | Execution trace |
| Frozen rule | Trace separate from business facts; linked instance/audit/callback evidence |
| Expected CTA | 返回业务实例; 查看回调验证证据; 打开审计中心; 查看模型资源用量 |
| Current CTA | 刷新; 详情; pagination |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Trace stages/correlation; timeout unknown not failure; no blind write retry; redacted payload |
| Current states | generic trace rows/status/detail |
| Expected terms | Technical Trace; Business Timeline; Audit Log; Correlation ID; idempotency |
| Current terms | Technical Trace; Business Timeline; Audit Log; Correlation ID; idempotency |
| Visual difference | High: generic trace table lacks stage chain/correlation, timeout-unknown result and redacted recovery evidence. |
| Functional difference | High: generic trace table lacks stage chain/correlation, timeout-unknown result and redacted recovery evidence. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal R10 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 70 组织与安全 · 用户 · 268:1182

#### [O01 组织与安全 · 9:8](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-8)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/users; /security/users/:id |
| Feature | Platform User management |
| Frozen rule | Stable PlatformUser canonical; bindings not principal ID; no implicit business role grant |
| Expected CTA | 新增用户; 批量导入; 导入组织; 批量赋角色; 管理业务角色; 查看审计 |
| Current CTA | 新增用户; 导入组织与用户; 现有 API 操作; 刷新; 详情; 编辑; 停用/启用; 保存; 执行 API 操作 |
| Expected tabs | 用户; 组织架构; 平台角色; 业务角色; 身份映射; 审计 |
| Current tabs |  |
| Expected states | Users with org/roles, identity statistics and audit; role responsibilities separate |
| Current states | enabled; disabled; generic form validation/detail |
| Expected terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Current terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Visual difference | High: generic catalog loses metrics, role-responsibility/identity/audit panels and formal tabs; API diagnostic CTA invented. |
| Functional difference | High: generic catalog loses metrics, role-responsibility/identity/audit panels and formal tabs; API diagnostic CTA invented. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O01 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O06 新增用户 · 100:379](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=100-379)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/users; /security/users/:id |
| Feature | Platform User management / modal-state |
| Frozen rule | Stable PlatformUser canonical; bindings not principal ID; no implicit business role grant |
| Expected CTA | 关闭; 取消; 创建用户 |
| Current CTA | 新增用户; 导入组织与用户; 现有 API 操作; 刷新; 详情; 编辑; 停用/启用; 保存; 执行 API 操作 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Stable PlatformUser create; registered org/role choices; independent grants |
| Current states | enabled; disabled; generic form validation/detail |
| Expected terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Current terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Visual difference | High: generic editor omits username/email/registered org/multi-business-role/platform-role controls and independent grant flow. |
| Functional difference | High: generic editor omits username/email/registered org/multi-business-role/platform-role controls and independent grant flow. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O06 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O08 新增用户 · 校验失败 · 126:547](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=126-547)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/users; /security/users/:id |
| Feature | Platform User management / modal-state |
| Frozen rule | Stable PlatformUser canonical; bindings not principal ID; no implicit business role grant |
| Expected CTA | 关闭; 取消; 修正示例值 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增用户 / 导入组织与用户 / 现有 API 操作 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 执行 API 操作 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Duplicate username/phone format errors; preserve inputs; no partial create/grant |
| Current states | enabled; disabled; generic form validation/detail |
| Expected terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Current terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Visual difference | High: duplicate username validation and no-partial-create/grant state not modeled; only generic phone/name errors. |
| Functional difference | High: duplicate username validation and no-partial-create/grant state not modeled; only generic phone/name errors. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O08 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O15 编辑用户与账号状态 · 146:984](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-984)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/users; /security/users/:id |
| Feature | Platform User management / modal-state |
| Frozen rule | Stable PlatformUser canonical; bindings not principal ID; no implicit business role grant |
| Expected CTA | 关闭; 取消; 保存用户修改 |
| Current CTA | 新增用户; 导入组织与用户; 现有 API 操作; 刷新; 详情; 编辑; 停用/启用; 保存; 执行 API 操作 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Stable ID readonly; lifecycle impact; disabled fails closed, historical facts retained |
| Current states | enabled; disabled; generic form validation/detail |
| Expected terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Current terms | Platform User; stable ID; Human User; Identity Binding; Platform Role; Business Role |
| Visual difference | High: generic edit missing stable-ID readonly and role/lifecycle impact; direct disable has no pending-task review. |
| Functional difference | High: generic edit missing stable-ID readonly and role/lifecycle impact; direct disable has no pending-task review. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O15 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 71 组织与安全 · 组织架构 · 268:1183

#### [O05 组织架构 · 36:187](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-187)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/organizations |
| Feature | Organization/import |
| Frozen rule | Stable organization/unit IDs; historical membership retained |
| Expected CTA | 查看成员; 导入组织; 管理业务角色; 查看全部成员; 批量赋角色; 打开导入预览 |
| Current CTA | 现有 API 操作; 新增企业组织; 新增组织单元; 编辑 / 移动; 停用/启用; 删除; 添加成员; 确认删除 |
| Expected tabs | 用户; 组织架构; 平台角色; 业务角色; 身份映射; 审计 |
| Current tabs |  |
| Expected states | Organization tree/selected unit/member table/import source and pending difference summary |
| Current states | organization tree; memberships; enabled/disabled; CRUD modal |
| Expected terms | Organization; Organization Unit; Membership; Source of Truth; External ID |
| Current terms | Organization; Organization Unit; Membership; Source of Truth; External ID |
| Visual difference | High: generic manual org/unit/member CRUD and API console replace formal import-driven tree/member/source-change layout and CTAs. |
| Functional difference | High: generic manual org/unit/member CRUD and API console replace formal import-driven tree/member/source-change layout and CTAs. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O05 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O03 导入组织与用户 · 36:178](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-178)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/organizations |
| Feature | Organization/import / modal-state |
| Frozen rule | Stable organization/unit IDs; historical membership retained |
| Expected CTA | 关闭; 取消; 导入156条通过记录 |
| Current CTA | 现有 API 操作; 新增企业组织; 新增组织单元; 编辑 / 移动; 停用/启用; 删除; 添加成员; 确认删除 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Import preview, employee ID priority, partial valid rows only, errors retained, no auto role grant |
| Current states | organization tree; memberships; enabled/disabled; CRUD modal |
| Expected terms | Organization; Organization Unit; Membership; Source of Truth; External ID |
| Current terms | Organization; Organization Unit; Membership; Source of Truth; External ID |
| Visual difference | High: current import matches phone only and existing unit name; missing employee-ID priority, hierarchical org preview and conflict results. |
| Functional difference | High: current import matches phone only and existing unit name; missing employee-ID priority, hierarchical org preview and conflict results. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O03 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O16 组织导入字段与差异 · 146:1035](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-1035)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/organizations |
| Feature | Organization/import / modal-state |
| Frozen rule | Stable organization/unit IDs; historical membership retained |
| Expected CTA | 关闭; 取消; 进入导入结果预览 |
| Current CTA | No corresponding designed modal/state; owner UI: 现有 API 操作 / 新增企业组织 / 新增组织单元 / 编辑 / 移动 / 停用/启用 / 删除 / 添加成员 / 确认删除 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Source+External ID+field authority mapping; conflict hold; external removal=disable |
| Current states | organization tree; memberships; enabled/disabled; CRUD modal |
| Expected terms | Organization; Organization Unit; Membership; Source of Truth; External ID |
| Current terms | Organization; Organization Unit; Membership; Source of Truth; External ID |
| Visual difference | High: source/external ID/field authority and configurable field mapping absent; current import overwrites phone-matched user. |
| Functional difference | High: source/external ID/field authority and configurable field mapping absent; current import overwrites phone-matched user. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O16 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 72 组织与安全 · 平台角色 · 268:1184

#### [O10 平台角色与菜单权限 · 101:399](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=101-399)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/platform-roles |
| Feature | Platform Role preview |
| Frozen rule | PlatformRole control plane; recursive menu action scope not runtime approval |
| Expected CTA | 新建平台角色; 保存权限变更; 预览受影响用户; 查看审计记录 |
| Current CTA | 新增平台角色; 批量分配角色; 刷新; 详情; 编辑; 停用/启用; 确认分配; 保存 |
| Expected tabs | 用户; 组织架构; 平台角色; 业务角色; 身份映射; 审计 |
| Current tabs |  |
| Expected states | Recursive menu visibility/page/action permissions; change diff/impact; last admin protected |
| Current states | generic enabled/disabled role records; replace single-role members |
| Expected terms | Control Plane Role; menu visibility; page access; action permission; not Business Role |
| Current terms | Control Plane Role; menu visibility; page access; action permission; not Business Role |
| Visual difference | High: generic roles table/bulk replace cannot represent recursive menu/page/action matrix, delta impact or last-admin safeguard. |
| Functional difference | High: generic roles table/bulk replace cannot represent recursive menu/page/action matrix, delta impact or last-admin safeguard. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O10 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O14 新建平台角色 · 143:922](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=143-922)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/platform-roles |
| Feature | Platform Role preview / modal-state |
| Frozen rule | PlatformRole control plane; recursive menu action scope not runtime approval |
| Expected CTA | 关闭; 取消; 创建平台角色 |
| Current CTA | 新增平台角色; 批量分配角色; 刷新; 详情; 编辑; 停用/启用; 确认分配; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Least-privilege new role draft; separate menu/action scope; no default high-risk grants |
| Current states | generic enabled/disabled role records; replace single-role members |
| Expected terms | Control Plane Role; menu visibility; page access; action permission; not Business Role |
| Current terms | Control Plane Role; menu visibility; page access; action permission; not Business Role |
| Visual difference | High: generic name/description/scope/members form lacks stable role code and least-privilege menu/action definitions. |
| Functional difference | High: generic name/description/scope/members form lacks stable role code and least-privilege menu/action definitions. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O14 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 73 组织与安全 · 业务角色 · 268:1185

#### [O02 业务角色 · 9:12](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-12)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 批量分配; 新增角色; 全部状态; 批量导入; 批量分配; 给用户分配角色 |
| Current CTA | 新增业务角色; 批量分配角色; 刷新; 详情; 编辑; 停用/启用; 确认分配; 保存 |
| Expected tabs | 用户; 组织架构; 平台角色; 业务角色; 身份映射; 审计 |
| Current tabs |  |
| Expected states | Enterprise-global role catalog; members and Business references, not Business ownership |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: generic role table uses editable business scope instead of global-role catalog/reference detail; missing import and formal summary. |
| Functional difference | High: generic role table uses editable business scope instead of global-role catalog/reference detail; missing import and formal summary. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O02 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O04 批量分配业务角色 · 36:179](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-179)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview / modal-state |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 关闭; 取消; 确认分配 |
| Current CTA | 新增业务角色; 批量分配角色; 刷新; 详情; 编辑; 停用/启用; 确认分配; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | ADD multiple roles to selected users; existing bindings skipped; no removal |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: assignPreviewRole replaces a single role member set; formal action is additive multi-role to selected users, skipping existing bindings. |
| Functional difference | High: assignPreviewRole replaces a single role member set; formal action is additive multi-role to selected users, skipping existing bindings. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O04 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision. Use additive idempotent assignments, preserving existing members; return per-item outcomes.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O07 新建全局业务角色 · 100:428](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=100-428)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview / modal-state |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 关闭; 取消; 创建角色 |
| Current CTA | 新增业务角色; 批量分配角色; 刷新; 详情; 编辑; 停用/启用; 确认分配; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Global Role Definition only, zero Business references, no auto grants/policy |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: role code/enterprise-global creation boundary absent; generic form exposes scope and members at create. |
| Functional difference | High: role code/enterprise-global creation boundary absent; generic form exposes scope and members at create. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O07 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O09 编辑全局业务角色 · 126:595](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=126-595)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview / modal-state |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 关闭; 取消; 保存角色修改 |
| Current CTA | 新增业务角色; 批量分配角色; 刷新; 详情; 编辑; 停用/启用; 确认分配; 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Stable role code readonly; edit description/name, no rewriting published policy |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: generic role edit has no stable readonly role code or published permission independence/impact handling. |
| Functional difference | High: generic role edit has no stable readonly role code or published permission independence/impact handling. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O09 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O12 角色停用影响 · 128:599](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-599)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview / modal-state |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 查看待办与影响; 停用角色 [disabled] |
| Current CTA | No corresponding designed modal/state; owner UI: 新增业务角色 / 批量分配角色 / 刷新 / 详情 / 编辑 / 停用/启用 / 确认分配 / 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Disable blocked by active tasks/Business references; show impact |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: direct generic disable ignores active Human Tasks and dependency impact; formal blocked state absent. |
| Functional difference | High: direct generic disable ignores active Human Tasks and dependency impact; formal blocked state absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O12 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O13 批量分配结果 · 128:614](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-614)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview / modal-state |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 查看角色与用户; 返回复核失败项 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增业务角色 / 批量分配角色 / 刷新 / 详情 / 编辑 / 停用/启用 / 确认分配 / 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Per-item assigned/skipped/failed result; successful changes retained, failed items unchanged |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: one all-or-error save does not represent per-user/per-role assigned/skipped/failed outcomes. |
| Functional difference | High: one all-or-error save does not represent per-user/per-role assigned/skipped/failed outcomes. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O13 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision. Use additive idempotent assignments, preserving existing members; return per-item outcomes.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O19 批量导入全局业务角色 · 155:1162](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=155-1162)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/business-roles |
| Feature | Global Business Role preview / modal-state |
| Frozen rule | Enterprise-global BusinessRole, no per-Business ownership; human assignment |
| Expected CTA | 关闭; 取消; 确认导入有效角色 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增业务角色 / 批量分配角色 / 刷新 / 详情 / 编辑 / 停用/启用 / 确认分配 / 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Role CSV field mapping/preview; unique role code; conflict hold; no user/Business auto binding |
| Current states | generic role records; one-role member replacement |
| Expected terms | global Business Role; Business Permission Policy; Role Binding |
| Current terms | 业务角色; 业务范围; 关联成员 |
| Visual difference | High: no role import flow or role-code conflict preview; generic CRUD only. |
| Functional difference | High: no role import flow or role-code conflict preview; generic CRUD only. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O19 composition/state through frontend Contract/Repository/Service only. Keep frontend preview configuration separate from any backend S1-03/real Permission Decision.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 74 组织与安全 · 身份映射 · 268:1186

#### [O11 渠道身份映射 · 101:712](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=101-712)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/identity-bindings |
| Feature | Identity binding/conflict |
| Frozen rule | Trusted issuer/subject → stable PlatformUser; phone only candidate; conflict no merge |
| Expected CTA | 处理身份冲突; 查看绑定审计; 确认绑定到平台用户; 改选已有平台用户 |
| Current CTA | 新增身份映射; 刷新; 详情; 编辑; 停用/启用; 保存 |
| Expected tabs | 用户; 组织架构; 平台角色; 业务角色; 身份映射; 审计 |
| Current tabs |  |
| Expected states | Verified external identity candidates; unique enabled human vs service identity; no silent merge |
| Current states | generic active/enabled/disabled bindings |
| Expected terms | Platform User; Identity Binding; verified external identity; Service Identity |
| Current terms | Platform User; Identity Binding; verified external identity; Service Identity |
| Visual difference | High: generic binding CRUD lacks trusted verification/candidate selection/service identity separation and no-merge checks. |
| Functional difference | High: generic binding CRUD lacks trusted verification/candidate selection/service identity separation and no-merge checks. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O11 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [O17 身份冲突人工处理 · 146:1086](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-1086)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/identity-bindings |
| Feature | Identity binding/conflict / modal-state |
| Frozen rule | Trusted issuer/subject → stable PlatformUser; phone only candidate; conflict no merge |
| Expected CTA | 关闭; 取消; 返回身份映射 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增身份映射 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Ambiguous candidates unresolved; no bind until trusted proof/unique match |
| Current states | generic active/enabled/disabled bindings |
| Expected terms | Platform User; Identity Binding; verified external identity; Service Identity |
| Current terms | Platform User; Identity Binding; verified external identity; Service Identity |
| Visual difference | High: conflict candidates/trusted proof/disabled unresolved binding modal absent. |
| Functional difference | High: conflict candidates/trusted proof/disabled unresolved binding modal absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal O17 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 75 组织与安全 · 审计 · 268:1187

#### [S01 审计记录 · 36:497](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-497)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/audit |
| Feature | Audit/export |
| Frozen rule | Read-only audit, export authorized/scoped and credential-safe |
| Expected CTA | 刷新记录; 导出记录; 查询; 查看影响范围; 查看数据源 |
| Current CTA | 导出审计记录; 刷新; 详情; 下载 CSV |
| Expected tabs | 用户; 组织架构; 平台角色; 业务角色; 身份映射; 审计 |
| Current tabs |  |
| Expected states | Readonly events/detail, filters, denied sample audit.export disabled |
| Current states | readonly generic audit list; confirmation checkbox |
| Expected terms | Audit Log; audit.export; redaction; immutable audit |
| Current terms | Audit Log; audit.export; redaction; immutable audit |
| Visual difference | High: generic audit list lacks metrics/filter/detail/impact; export visible without separate permission context. |
| Functional difference | High: generic audit list lacks metrics/filter/detail/impact; export visible without separate permission context. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal S01 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [S02 审计导出授权与确认 · 152:1118](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=152-1118)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /security/audit |
| Feature | Audit/export / modal-state |
| Frozen rule | Read-only audit, export authorized/scoped and credential-safe |
| Expected CTA | 关闭; 取消; 提交导出任务示例 |
| Current CTA | 导出审计记录; 刷新; 详情; 下载 CSV |
| Expected tabs |  |
| Current tabs |  |
| Expected states | Independent authorized export actor; scope/time/fields/reason; redaction; export audited |
| Current states | readonly generic audit list; confirmation checkbox |
| Expected terms | Audit Log; audit.export; redaction; immutable audit |
| Current terms | Audit Log; audit.export; redaction; immutable audit |
| Visual difference | High: one checkbox + immediate CSV download lacks actor/scope/time/fields/reason task and export audit. |
| Functional difference | High: one checkbox + immediate CSV download lacks actor/scope/time/fields/reason task and export audit. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal S02 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 80 系统设置 · 模型配置 · 268:1188

#### [M01 模型配置 · 9:11](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-11)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 批量测试连接; 新增模型; 全部类型; 全部状态; 同步到网关; 测试连接; 编辑配置; 查看停用影响 |
| Current CTA | 新增模型配置; 刷新; 详情; 编辑; 停用/启用; 保存; 编辑配置; 检查配置 |
| Expected tabs | 模型配置; 平台模型策略; 网关状态 |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Model registry/list/detail, validation evidence, usage links, masked credential, lifecycle impact |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: generic list/detail lacks side-by-side evidence/usage, batch test/gateway sync/impact actions and registered model states. |
| Functional difference | High: generic list/detail lacks side-by-side evidence/usage, batch test/gateway sync/impact actions and registered model states. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M01 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M02 新增模型 · 36:177](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-177)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 测试连接与能力; 保存到模型列表 |
| Current CTA | 新增模型配置; 刷新; 详情; 编辑; 停用/启用; 保存; 编辑配置; 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Unverified model draft; provider/environment/location separate; capability claims not proof |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: generic model editor lacks provider/env/location/protocol and unverified capability-state flow. |
| Functional difference | High: generic model editor lacks provider/env/location/protocol and unverified capability-state flow. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M02 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M05 编辑模型 · 修订草稿 · 89:305](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=89-305)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 测试连接与能力; 保存修订草稿 |
| Current CTA | 新增模型配置; 刷新; 详情; 编辑; 停用/启用; 保存; 编辑配置; 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | New model revision draft; old production revision preserved; endpoint change invalidates evidence |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: current save mutates enabled model record in place rather than new revision draft preserving production reference. |
| Functional difference | High: current save mutates enabled model record in place rather than new revision draft preserving production reference. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M05 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M06 模型连接与能力 · 检测中 · 89:373](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=89-373)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 查看失败示例; 查看成功示例 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Connection/capability test in progress; separate results; no actual LLM call in preview |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: testing state and per-capability evidence absent; only synchronous structure-string check. |
| Functional difference | High: testing state and per-capability evidence absent; only synchronous structure-string check. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M06 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M07 模型检测失败 · 91:341](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=91-341)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 重新检测; 保存未验证草稿 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Validation failed; redacted error; save unverified draft or retry; no production eligibility |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: failed model validation with retry/save-unverified flow absent. |
| Functional difference | High: failed model validation with retry/save-unverified flow absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M07 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M08 模型能力验证通过 · 92:359](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=92-359)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 测试连接与能力; 保存验证结果 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Verified specific capabilities only; untested Vision/Long Context not implied |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: per-capability verified evidence and explicit untested capability limits absent. |
| Functional difference | High: per-capability verified evidence and explicit untested capability limits absent. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M08 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M09 使用凭据引用的模型草稿 · 155:1048](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=155-1048)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 测试连接与能力; 保存到模型列表 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Existing credential reference selected; still unverified until connection/capability tests |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | Medium: credential:// free-text reference exists, but controlled chooser and still-unverified state absent. |
| Functional difference | Medium: credential:// free-text reference exists, but controlled chooser and still-unverified state absent. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal M09 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M15 模型停用影响 · 128:645](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-645)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 查看生效策略; 停用模型 [disabled] |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Disable blocked while production policies/deployments depend; replacement safety/egress checks |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: direct generic disable does not block production dependencies or show replacement/egress impact. |
| Functional difference | High: direct generic disable does not block production dependencies or show replacement/egress impact. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M15 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M16 模型凭据与协议配置 · 147:1038](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-1038)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 选择已有凭据示例; 新增凭据表单示例 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Choose existing vs safely create credential; no plaintext copy/logging |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: credential-selection vs secure-create modal branch absent; do not add actual credential service. |
| Functional difference | High: credential-selection vs secure-create modal branch absent; do not add actual credential service. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M16 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M17 安全新增模型凭据 · 152:988](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=152-988)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 保存为凭据引用 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Controlled secret form preview; return credential ID only; no real secret persistence |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: controlled preview secret-form-to-reference state absent; must not persist/log real secret in mock/localStorage. |
| Functional difference | High: controlled preview secret-form-to-reference state absent; must not persist/log real secret in mock/localStorage. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M17 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M18 选择已有模型凭据 · 149:997](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=149-997)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/models; /settings/models/:id |
| Feature | Model Registry/validation/credential / modal-state |
| Frozen rule | Model Registry references credentials; validate chat/stream/tools/schema separately; immutable revisions |
| Expected CTA | 关闭; 取消; 使用测试凭据引用 |
| Current CTA | No corresponding designed modal/state; owner UI: 新增模型配置 / 刷新 / 详情 / 编辑 / 停用/启用 / 保存 / 编辑配置 / 检查配置 |
| Expected tabs |  |
| Current tabs | detail: 模型配置; detail: 能力与验证; detail: 运行状态 |
| Expected states | Filter credential refs by environment/provider/authorization; revoked ref disabled |
| Current states | enabled/disabled; structure check only; generic CRUD |
| Expected terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Current terms | Model Registry; Capability Evidence; Credential Reference; Model Revision; health ≠ capability |
| Visual difference | High: credential picker with environment/provider/authorization/revocation filters absent; design placeholder says role and needs semantic correction. |
| Functional difference | High: credential picker with environment/provider/authorization/revocation filters absent; design placeholder says role and needs semantic correction. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M18 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 81 系统设置 · 平台模型策略 · 268:1189

#### [M03 平台模型策略 · 28:1001](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-1001)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/model-policy; /settings/policy |
| Feature | Platform model policy/governance |
| Frozen rule | Policy inheritance only tightens; Entitlement ≠ Permission ≠ Quota |
| Expected CTA | 恢复默认; 保存平台策略; 运行策略验证; 返回模型配置 |
| Current CTA | M03 保存策略; M20 放弃未保存修改; M20 保存平台策略; M20 运行结构验证; M20 返回模型配置 |
| Expected tabs | 模型配置; 平台模型策略; 网关状态 |
| Current tabs |  |
| Expected states | Six platform task model bindings, separate pools/budgets/concurrency/priority, versioned policy |
| Current states | generic policy form; governance form; notice only |
| Expected terms | Platform Model Policy; Agent Model Policy; Effective Policy; Entitlement ≠ Permission ≠ Quota |
| Current terms | Platform Model Policy; Agent Model Policy; Effective Policy; Entitlement ≠ Permission ≠ Quota |
| Visual difference | High: Chat/Embedding/budget/timeout form replaces six platform task bindings and pool/scheduler/version boundaries. |
| Functional difference | High: Chat/Embedding/budget/timeout form replaces six platform task bindings and pool/scheduler/version boundaries. |
| Severity | HIGH |
| Required fix | Implement the retrieved formal M03 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |

#### [M20 Policy & Entitlement Center · 375:426](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=375-426)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /settings/model-policy; /settings/policy |
| Feature | Platform model policy/governance |
| Frozen rule | Policy inheritance only tightens; Entitlement ≠ Permission ≠ Quota |
| Expected CTA | 恢复默认; 保存平台策略; 运行策略验证; 返回模型配置 |
| Current CTA | M03 保存策略; M20 放弃未保存修改; M20 保存平台策略; M20 运行结构验证; M20 返回模型配置 |
| Expected tabs | 模型配置; 平台模型策略; 网关状态 |
| Current tabs |  |
| Expected states | Effective policy domains and sources, separate entitlement/permission/quota, protected inheritance |
| Current states | generic policy form; governance form; notice only |
| Expected terms | Platform Model Policy; Agent Model Policy; Effective Policy; Entitlement ≠ Permission ≠ Quota |
| Current terms | Platform Model Policy; Agent Model Policy; Effective Policy; Entitlement ≠ Permission ≠ Quota |
| Visual difference | Medium: overall domains/governance layout exists, but controls say discard/structure-check instead of defaults/policy-validation, typed source/effective values and impact missing. |
| Functional difference | Medium: overall domains/governance layout exists, but controls say discard/structure-check instead of defaults/policy-validation, typed source/effective values and impact missing. |
| Severity | MEDIUM |
| Required fix | Implement the retrieved formal M20 composition/state through frontend Contract/Repository/Service only.  |
| Source evidence | LIVE_CONTEXT_SCREENSHOT_INSPECTED |
| Implementation / QA | AUDITED_DIFFERENCES_FOUND; NOT_IMPLEMENTED; BROWSER_QA_NOT_RUN |


### 82 登录与会话 · 268:1190

#### [L01 平台登录 · 124:540](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=124-540)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /login |
| Feature | Session |
| Frozen rule | H02,H09,H12 |
| Expected CTA | 登录并进入工作台；企业单点登录；登录失败示例 |
| Current CTA | 账号下拉；登录跳Portal；SSO继续预览登录 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 账户输入、密码预览、成功进入D01 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；字段类型/登录落点不符；登录记录未形成可复用预览主体上下文 |
| Functional difference | 字段类型/登录落点不符；登录记录未形成可复用预览主体上下文 |
| Severity | HIGH |
| Required fix | 用Mock会话公共服务驱动；不收集真实凭据 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [L02 登录失败 · 126:629](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=126-629)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /login?state=failed |
| Feature | Session |
| Frozen rule | H02,H12 |
| Expected CTA | 返回重新登录；企业单点登录；失败示例 |
| Current CTA | 通用Alert代替完整失败状态 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 凭据错误保留输入；不泄露账户是否存在 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；状态文案/留存输入及重试路径不足 |
| Functional difference | 状态文案/留存输入及重试路径不足 |
| Severity | HIGH |
| Required fix | 补安全错误展示与回到原表单 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [L03 登录已过期 · 128:573](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-573)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /login?state=expired (overlay) |
| Feature | Session |
| Frozen rule | H02,H11,H12 |
| Expected CTA | 重新登录；退出当前会话 |
| Current CTA | 顶部Alert，没有正式过期弹层 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 会话过期；未保存草稿保留 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 680×374；需按实读截图复原布局/密度/状态；680×374弹层未实现 |
| Functional difference | 680×374弹层未实现 |
| Severity | HIGH |
| Required fix | 独立过期弹层、退出/重入上下文；无自动丢草稿 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [L04 企业单点登录 · 128:586](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-586)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /login (SSO overlay) |
| Feature | Session |
| Frozen rule | H02,H09 |
| Expected CTA | 演示认证成功；查看认证失败 |
| Current CTA | 仅继续预览登录 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 680×352预览成功/失败；不得声称真实认证 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 680×352；需按实读截图复原布局/密度/状态；企业单点登录弹层字段、CTA与落点不符 |
| Functional difference | 企业单点登录弹层字段、CTA与落点不符 |
| Severity | HIGH |
| Required fix | 按正式预览两分支实现，不伪造真实OIDC |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |


### 83 用户端 · 对话与我的业务 · 268:1191

#### [U01 Agent用户端 · 36:807](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-807)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId |
| Feature | End User |
| Frozen rule | §5.8,§5.12,H10 |
| Expected CTA | 修改申请信息；确认提交申请；发送；添加附件 |
| Current CTA | 直接编辑全部表单；额外响应场景选择器 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 摘要确认→修改→返回确认；只在显式确认执行业务命令 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；缺正式摘要卡/引用/右侧业务身份上下文；发明产品场景下拉 |
| Functional difference | 缺正式摘要卡/引用/右侧业务身份上下文；发明产品场景下拉 |
| Severity | HIGH |
| Required fix | 由统一Interaction Schema驱动摘要与编辑分离；去掉无来源场景菜单 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U02 申请已提交 · 49:240](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=49-240)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId (submitted) |
| Feature | End User |
| Frozen rule | §5.8,§5.9,H10 |
| Expected CTA | 查看申请进度；返回对话 |
| Current CTA | 查看业务实例链接，表单仍占据确认区域 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 已提交只读；同一requestId、actor、revision |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；提交前后卡片不符，缺正式进度入口及锁定版本上下文 |
| Functional difference | 提交前后卡片不符，缺正式进度入口及锁定版本上下文 |
| Severity | HIGH |
| Required fix | 提交成功刷新同一业务事实，重复提交fail closed |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U03 我的业务与进度 · 50:244](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=50-244)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /agents/:agentId/my-work |
| Feature | End User |
| Frozen rule | §5.8,H10 |
| Expected CTA | 查看申请对话；选定事项与时间线 |
| Current CTA | 通用待办列表/跳实例 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 当前Agent承载范围；同源RuntimeTask/BusinessInstance |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；缺业务表格+选中时间线+右侧身份/流程面板 |
| Functional difference | 缺业务表格+选中时间线+右侧身份/流程面板 |
| Severity | HIGH |
| Required fix | 实现Agent范围读模型，不复制待办事实 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U04 修改采购申请信息 · 143:778](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=143-778)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId (edit overlay) |
| Feature | End User |
| Frozen rule | H10,H12,H14 |
| Expected CTA | 取消；保存并返回确认 |
| Current CTA | 确认提交申请直接创建实例 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 物品、整数数量、两位单价、只读总额、用途、供应商、手机号 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 720×672；需按实读截图复原布局/密度/状态；720×672左标签148表单未实现，字段契约泛化错误 |
| Functional difference | 720×672左标签148表单未实现，字段契约泛化错误 |
| Severity | HIGH |
| Required fix | 编辑仅保存确认草稿，不执行Action；总额从合法输入计算 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U05 申请字段校验失败 · 155:1117](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=155-1117)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId (invalid edit) |
| Feature | End User |
| Frozen rule | H11,H12,H14 |
| Expected CTA | 修正字段；保存并返回确认 |
| Current CTA | 通用必填/数值大于0错误 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 字段旁错误；非法数量时总额不可用；保留其他输入 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 720×672；需按实读截图复原布局/密度/状态；数量未限制整数，金额/手机号校验与错误布局缺失 |
| Functional difference | 数量未限制整数，金额/手机号校验与错误布局缺失 |
| Severity | HIGH |
| Required fix | 公共Service验证精度/范围，字段级错误保留草稿 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U06 业务附件上传与重试 · 152:1075](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=152-1075)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId (attachment overlay) |
| Feature | End User |
| Frozen rule | H09,H10,H12 |
| Expected CTA | 选择附件；重试上传；返回申请 |
| Current CTA | 只保存附件名称，5MB客户端检查 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 附件关联任务/实例；类型大小/访问范围/失败重试 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 720×694；需按实读截图复原布局/密度/状态；缺720×694附件列表/处理状态；业务附件与知识区别不显式 |
| Functional difference | 缺720×694附件列表/处理状态；业务附件与知识区别不显式 |
| Severity | HIGH |
| Required fix | 统一附件Mock仓储记录上下文，预览不上传真实内容 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U07 Agent Portal · 365:52](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=365-52)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /portal |
| Feature | End User |
| Frozen rule | §5.8,H10 |
| Expected CTA | 查看申请对话；打开全局MyWork；选择Agent |
| Current CTA | 搜索Agent额外入口；办理进度跳管理Runtime；切换身份 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 可访问Agent/Version/能力范围/最近使用/状态；选中活动 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；表格缺最近使用；用户侧导航/右侧身份与formal有差异 |
| Functional difference | 表格缺最近使用；用户侧导航/右侧身份与formal有差异 |
| Severity | HIGH |
| Required fix | 完整Portal读模型，用户实例入口不跳管理端 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U08 全局 My Work · 365:190](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=365-190)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /my-work |
| Feature | End User |
| Frozen rule | §5.8,§5.9,H10 |
| Expected CTA | 选择事项；查看对话；允许的任务操作 |
| Current CTA | 通用表格即时approve/reject/return |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 全局任务按来源Agent聚合；提交逐次校验任务条件 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；缺时间线、当前任务、允许操作及身份上下文 |
| Functional difference | 缺时间线、当前任务、允许操作及身份上下文 |
| Severity | HIGH |
| Required fix | 共用同一事实源与公共动作服务，按权限/状态展示 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |


### 84 用户端 · 移动H5 · 268:1192

#### [U10 H5对话与业务卡片 · 150:953](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=150-953)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5 /conversation/:agentId (mobile) |
| Feature | End User |
| Frozen rule | §5.8,H09,H10,H11 |
| Expected CTA | 修改申请信息；确认提交申请；发送；添加附件 |
| Current CTA | 桌面页面缩成单列；额外底部三导航 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 430×932对话/确认卡与固定composer |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；/h5实际路由Portal；缺独立H5顶栏/卡片分组 |
| Functional difference | /h5实际路由Portal；缺独立H5顶栏/卡片分组 |
| Severity | HIGH |
| Required fix | H5使用相同Schema和服务，独立移动布局 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U11 H5申请表单 · 150:982](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=150-982)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId (mobile edit) |
| Feature | End User |
| Frozen rule | H10,H12,H14 |
| Expected CTA | 返回；保存并返回确认 |
| Current CTA | 直接提交的通用表单 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 全页表单，数字键盘；qty×unitPrice只读 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；移动字段顺序/类型/总额未按正式设计 |
| Functional difference | 移动字段顺序/类型/总额未按正式设计 |
| Severity | HIGH |
| Required fix | 复用桌面验证契约，移动编辑返回确认 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U12 H5业务办理进度 · 150:1016](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=150-1016)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/instances/:id (progress) |
| Feature | End User |
| Frozen rule | H09,H10,H14 |
| Expected CTA | 返回对话；查看有权审批人示例；查看完成结果示例 |
| Current CTA | 通用Runtime跳转 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 申请人无审批权；查看独立授权演示不赋权 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；未明确独立demo actor；进度布局复用管理端 |
| Functional difference | 未明确独立demo actor；进度布局复用管理端 |
| Severity | HIGH |
| Required fix | 按实例状态与可信预览actor显示许可动作 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U13 H5有权审批 · 150:1041](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=150-1041)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/instances/:id (authorized task) |
| Feature | End User |
| Frozen rule | H02,H10,H14 |
| Expected CTA | 审批通过示例；驳回；退回补录示例 |
| Current CTA | 通用立即操作 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 有权李四；意见；明确确认；禁止申请人自审 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；缺移动审批卡/理由/确认；权限状态不能被场景参数放宽 |
| Functional difference | 缺移动审批卡/理由/确认；权限状态不能被场景参数放宽 |
| Severity | HIGH |
| Required fix | 公共任务命令验证actor/归属/状态/revision，Mock不等于后端权限实现 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U14 H5业务完成 · 150:1067](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=150-1067)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/instances/:id (completed) |
| Feature | End User |
| Frozen rule | §5.9,H03,H10 |
| Expected CTA | 查看完成时间线；返回对话 |
| Current CTA | 通用实例详情 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 审批→幂等外部写→已验证回调→完成 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；缺完整移动完成卡和事实驱动结果 |
| Functional difference | 缺完整移动完成卡和事实驱动结果 |
| Severity | HIGH |
| Required fix | 回调验证后才显示完成，不由聊天/按钮模拟成功 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U15 H5申请已驳回 · 171:1086](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=171-1086)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/instances/:id (rejected) |
| Feature | End User |
| Frozen rule | H10,H14 |
| Expected CTA | 重新填写申请示例；返回对话 |
| Current CTA | 通用详情，无专属驳回状态 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 驳回终态；重填创建新确认/新实例 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；可能从通用操作重复推进终态；缺终态移动布局 |
| Functional difference | 可能从通用操作重复推进终态；缺终态移动布局 |
| Severity | HIGH |
| Required fix | 保留原实例历史，新申请不重开旧实例 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U16 H5退回补录 · 171:1111](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=171-1111)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/instances/:id (returned) |
| Feature | End User |
| Frozen rule | H10,H12,H14 |
| Expected CTA | 确认补录并重提；返回 |
| Current CTA | 泛化return操作 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 同一实例补录；数量/单价/总额只读；回审批 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；缺补录字段权限与同一实例修订保持 |
| Functional difference | 缺补录字段权限与同一实例修订保持 |
| Severity | HIGH |
| Required fix | 补录公共契约限制可写字段，不直接下单或创建另实例 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U17 H5完成时间线 · 171:1146](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=171-1146)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/instances/:id (timeline) |
| Feature | End User |
| Frozen rule | §5.9,§5.13,H10 |
| Expected CTA | 返回；查看原始对话 |
| Current CTA | 管理端时间线 |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 终态真实事件/时间/操作者；不重复动作 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；缺移动Timeline分组/版本关联，运行视图可能读可变定义 |
| Functional difference | 缺移动Timeline分组/版本关联，运行视图可能读可变定义 |
| Severity | HIGH |
| Required fix | 用实例不可变版本及结构化事件展示 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U18 H5字段校验失败 · 171:1171](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=171-1171)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /conversation/:agentId (mobile invalid) |
| Feature | End User |
| Frozen rule | H11,H12,H14 |
| Expected CTA | 修正错误；保存并返回确认 |
| Current CTA | 通用单条Alert |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 字段级数量/手机号错误；总额不可用 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 430×932；需按实读截图复原布局/密度/状态；非法数量未显示对应总额无效；缺本地错误留存 |
| Functional difference | 非法数量未显示对应总额无效；缺本地错误留存 |
| Severity | HIGH |
| Required fix | 复用U05公共验证并实现H5布局 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [U19 H5操作反馈 · 175:1149](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=175-1149)

| Audit field | Evidence / difference |
| --- | --- |
| Route | /h5/* (feedback overlay) |
| Feature | End User |
| Frozen rule | H10,H11,H12 |
| Expected CTA | 关闭；查看相关页面 |
| Current CTA | 通用Alert |
| Expected tabs | 对话 / 我的工作 / 我的待办 / 历史会话（桌面）；H5返回/标题，无后台导航 |
| Current tabs | Portal / 对话 / 我的工作 / 全局待办 / 切换预览身份；移动bottom nav |
| Expected states | 398×238上下文反馈；结果真实发生才成功 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 398×238；需按实读截图复原布局/密度/状态；没有移动反馈弹层与返回上下文 |
| Functional difference | 没有移动反馈弹层与返回上下文 |
| Severity | HIGH |
| Required fix | 同源结果反馈，关联对象路由，不全局乱跳 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |


### 85 通用交互与异常 · 268:1193

#### [G01 操作反馈 · 125:548](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=125-548)

| Audit field | Evidence / difference |
| --- | --- |
| Route | contextual feedback overlay (no route) |
| Feature | Shared interaction |
| Frozen rule | H11,H12 |
| Expected CTA | 关闭；查看相关页面 |
| Current CTA | 各页Alert或Toast |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 680×226；业务事务成功后显示成功 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 680×226；需按实读截图复原布局/密度/状态；通用反馈缺对象/修订/应用变更与返回上下文 |
| Functional difference | 通用反馈缺对象/修订/应用变更与返回上下文 |
| Severity | HIGH |
| Required fix | 统一确认结果反馈但保留各模块具体语义 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [G02 保存版本冲突 · 128:660](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-660)

| Audit field | Evidence / difference |
| --- | --- |
| Route | revision conflict overlay (no route) |
| Feature | Shared interaction |
| Frozen rule | H04,H11,H12 |
| Expected CTA | 查看差异；继续编辑；关闭 |
| Current CTA | 保存冲突错误字符串 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 基准/最新revision对比；保留草稿；不能LWW |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 680×412；需按实读截图复原布局/密度/状态；有乐观锁但缺完整差异/继续编辑UI |
| Functional difference | 有乐观锁但缺完整差异/继续编辑UI |
| Severity | HIGH |
| Required fix | 冲突专用共享弹层，不自动覆盖或丢弃修改 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [G03 配额与排队超时 · 128:674](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=128-674)

| Audit field | Evidence / difference |
| --- | --- |
| Route | quota/queue feedback overlay (no route) |
| Feature | Shared interaction |
| Frozen rule | H07,H10,H12 |
| Expected CTA | 重试；查看资源池/策略；关闭 |
| Current CTA | 通用ErrorState |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 模型未执行→业务Action未发生；回退受egress约束 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 680×412；需按实读截图复原布局/密度/状态；缺配额/排队上下文及安全回退说明 |
| Functional difference | 缺配额/排队上下文及安全回退说明 |
| Severity | HIGH |
| Required fix | 公共Mock配额结果模型，明确未执行与结果未知区别 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [G04 通用空态与局部加载失败 · 151:979](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=151-979)

| Audit field | Evidence / difference |
| --- | --- |
| Route | shared empty/loading/error states (no route) |
| Feature | Shared interaction |
| Frozen rule | H11,H12 |
| Expected CTA | 按当前页面职责重试/允许的首次创建 |
| Current CTA | 通用创建第一条记录易误用 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 空、筛选无结果、局部加载、连接失败、无权限等九态 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；通用空态可能给自动生成/只读实体创建CTA；错误后计数0 |
| Functional difference | 通用空态可能给自动生成/只读实体创建CTA；错误后计数0 |
| Severity | HIGH |
| Required fix | 各页显式空态操作策略；loading/error不伪装为空 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [G05 搜索筛选与分页示例 · 152:1032](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=152-1032)

| Audit field | Evidence / difference |
| --- | --- |
| Route | contextual search/filter overlay (no route) |
| Feature | Shared interaction |
| Frozen rule | H11,H12 |
| Expected CTA | 查询；重置；翻页；关闭 |
| Current CTA | 查询过滤/通用表格分页 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 筛选改变回第1页；失败留条件；过期响应取消 |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 720×694；需按实读截图复原布局/密度/状态；720×694筛选表单无统一契约，分页仅本地快照 |
| Functional difference | 720×694筛选表单无统一契约，分页仅本地快照 |
| Severity | HIGH |
| Required fix | 公共查询契约含loading/error/count/page，取消过时结果 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

#### [G06 Dynamic Interaction Schema · 366:90](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=366-90)

| Audit field | Evidence / difference |
| --- | --- |
| Route | Interaction Schema patterns (no route) |
| Feature | Shared interaction |
| Frozen rule | §5.8,§5.9,H09,H10,H12 |
| Expected CTA | Schema定义的摘要/字段/附件/任务/查询/确认/重试动作 |
| Current CTA | 通用申请表单与管理Runtime；缺多形态渲染 |
| Expected tabs | 按原画板，无新增二级侧栏 |
| Current tabs | 当前通用壳或弹层 |
| Expected states | 九类组合投影；readonly/masked/action权限/object+revision |
| Current states | 通用记录status / Alert；完整设计状态尚未实现 |
| Expected terms | Platform User / Runtime Task / Business Instance；BusinessStatus≠WorkflowState≠TaskStatus≠IntegrationStatus |
| Current terms | 预览用户；交互预览场景；通用status |
| Visual difference | 正式参考 1448×1086；需按实读截图复原布局/密度/状态；共享示例含继承G04旧按钮注释，不是新增用户管理功能；当前缺渲染语义 |
| Functional difference | 共享示例含继承G04旧按钮注释，不是新增用户管理功能；当前缺渲染语义 |
| Severity | HIGH |
| Required fix | 按H10权威Schema模式实现，旧示例CTA不变成新路由 |
| Source evidence | LIVE_METADATA_AND_DESIGN_CONTEXT_SCREENSHOT_VERIFIED |
| Implementation / QA | FOUND_NOT_FIXED / BROWSER_QA_NOT_RUN |

## Validation at the audit baseline

2026-09-22 pnpm run ci: lint PASS, typecheck PASS,12 test files /28 tests PASS, build PASS. Known bpmn-js chunk >500KB warning remains. This green baseline does not prove product conformance. Backend regression and browser F9 QA have not been rerun at this checkpoint; earlier F8 results are not relabeled.
