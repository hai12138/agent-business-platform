# F9 Final Acceptance — 2026-09-22

## TASK / STATUS

F9 — Frozen Product Spec + Figma Full Conformance Audit & Correction.

**PASS_WITH_LIMITATIONS** for the authorized frontend Mock/Hybrid scope. All required representative surfaces have an explicit visual verdict; no known HIGH/MEDIUM residual remains in the current169-board map. This is not a claim of169 pixel-identical screens, production authorization, real external integration or completed Backend roadmap.

## BRANCH / COMMITS

- Branch: `codex/frontend-f9-conformance-correction`.
- F8 baseline: `f75c3df806f8724ce43cbb14abe98b28196657e8`.
- F9 audit: `cc9ca23`; frozen rules: `e7e9e24`.
- Implementation checkpoints: `ad0423fd31dcb0539522e767ca6d75a1d68d480d`, `d5de307ba7dccc917754187158084788cb800c7a`.
- Final local checkpoint contains this report; its definitive hash is the enclosing Git commit and handoff message. No remote push.

## FIGMA ACCESS RESULT / FIGMA PAGES AUDITED / FIGMA BOARDS AUDITED

Live metadata, Design Context and returned source screenshots inspected for36 formal Page groups /169 unique boards from file `P3nNWP4bZcvk4AezStR52E`. Supporting H01–H18 and14 shared component variant sets were read. Source reads resumed normally after quota/transport recovery; no workaround source was substituted. Figma was not modified. Code Connect is seat/plan restricted: mapping availability is UNKNOWN, not verified absent.

## PRODUCT RULES AUDITED / SPEC VIOLATIONS FOUND / SPEC VIOLATIONS FIXED

All14 invariants UI-01–UI-14 in [Frozen UI Rules](FROZEN-UI-RULES.md) were checked, plus shared object/revision/result/identity rules. Original findings remain in [the immutable source audit](F9-CONFORMANCE-AUDIT.md); the current map records each correction and remaining low difference.

Corrected groups include generated-only Knowledge Requirements; no Business templates or fabricated completeness; resource provenance and explicit binding; shared Blueprint revisions; immutable published versions; Business/Enterprise Capability separation; Agent assembly-only boundaries; typed business/workflow/task/integration state; Human/Service identity separation; additive role assignment and independent control-plane/runtime checks; exact-version TEST→PROD and routing rollback; verified callback deduplication/isolation; unified desktop/H5 interaction schema; and formal menu/CTA/shared-layout alignment.

Ordinary missing APIs stayed in [Backend Contract Gaps](BACKEND_CONTRACT_GAPS.md). No Backend schema, migration, API, S1-03/Casbin, DSH or Flowable implementation was added.

## CTA VIOLATIONS / TERMINOLOGY VIOLATIONS

No known remaining forbidden core CTA or terminology violation in the audited product surfaces. The final browser guard checks rendered controls and all eight primary navigation groups; its negative fixture proves violations fail. Old source/sample terms in documentation or legitimate contextual “我的业务”/data-binding text are classified, not blindly replaced. No manual requirement creation, template market, fake Business percentage, developer scenario menu or generic route fallback was retained.

## Module results

| Required result | Verdict and evidence boundary |
| --- | --- |
| KNOWLEDGE REQUIREMENT RESULT | Generated-only, deduplicated source linkage; explicit coverage/version/access confirmation; upload or retrieval hit alone is not verification. |
| BUSINESS CENTER RESULT | Versioned Blueprint, proposal/confirmation, typed read-only Capability contract and actual referenced-resource counts; formal list/create/designer composition restored. |
| AGENT CENTER RESULT | Published Business Capability assembly, Required vs Extra Knowledge, registry-qualified models and tightening-only effective policy; examples outside Page code. |
| RESOURCE CENTER RESULT | Knowledge lifecycle, source authority, candidate discovery, bounded JSON/YAML/local refs and CSV/XLSX; explicit confirmation, no external execution. |
| RUNTIME RESULT | Immutable version promotion, independent synthetic release entitlement, atomic receipt/channel transition with captured revision checks; separate facts/trace/isolation; unknown aggregates stay unknown. |
| SECURITY RESULT | Stable IDs, disjoint Human/Service principals, disabled fail-closed actions, additive bindings, source-aware imports, masked queries and formal users/organization overview. Preview checks are not a server authorization engine. |
| USER SIDE RESULT | Portal/Conversation/global and Agent-scoped My Work share facts; stable actor-scoped conversation history; schema edit/confirm, attachment retry, approval/return/rejection and H5 completion flows verified. |

## FIGMA → ROUTE → CODE MAPPING

[Current implementation map](FIGMA_IMPLEMENTATION_MAP.md):169 unique node rows /36 feature groups, each with route, React page, shared components, public Repository/Service, mode, implementation status, visual evidence and precise residual. Modals/state sheets do not become artificial product routes. `BROWSER_STATE_COVERED` is deliberately distinguished from individually inspected visual comparisons.

## VISUAL QA — 17 required representatives

Source screenshot from live Design Context was compared with browser output at the formal viewport (1586×992,1448×1086 or H5 430×932 as applicable). The current code uses actual synthetic repository records, not the source's fixed totals. All17: **PASS_WITH_MINOR_DIFFERENCE**; no representative FAIL remains. Local evidence is ignored and deliberately not committed.

| Surface / Figma source | Verdict | Browser evidence | Concrete remaining difference |
| --- | --- | --- | --- |
| 工作台 / [D01 工作台](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-2) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/dashboard/D01-desktop.png; tools/frontend-f9-dashboard.cjs | Approved D01 exception; dataset references and prior-week snapshots are unrecorded and shown as —; live names/counts differ from examples. |
| 用户 / [O01 组织与安全](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-8) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/security-overview/O01-overview.png; .local/frontend-f9/audit/security-overview-qa.md | Actual fixture counts and audit/role text differ from fixed Figma examples; four actual business roles increase card height; common enabled/disabled badges remain English. Unknown statistics intentionally show 未记录. |
| 组织架构 / [O05 组织架构](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-187) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/security-overview/O05-selected-unit.png; .local/frontend-f9/security-overview/O05-root-descendants.png; .local/frontend-f9/audit/security-overview-qa.md | Only two recorded members and three departments versus populated source example; unrecorded owner/import/pending metadata is honest unknown, not fabricated. Card spacing and lifecycle badge wording differ slightly. |
| 业务列表 / [B01 业务列表](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-3) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/business-conformance/B01-1586x992.png | Fresh source-size 1586x992 comparison: all columns and footer visible. Actual seven preview rows vs source five require internal table scrolling; numeric previous/next pagination differs from source page-number control. Brand override and shared accessible status-color adjustments are approved. |
| 业务创建 / [B02 创建业务](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-9) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/business-conformance/B02-analysis.png | Fresh 1448x1086 comparison: all panels and next action fit first viewport. Resource suggestions use registered Mock candidates, not semantic AI ranking. Free-text supplement is preserved; structured updates use explicit role/binding/reminder commands, not arbitrary natural-language re-analysis. |
| Business Designer / [B03 业务设计器](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-10) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/representative-final/B03.png; .local/frontend-f9/business-agent-boards/B07-BPMN.png | Projection zoom control absent; empty revision history lacks explicit empty message; resources start lower than source. Fresh 1448x1086 comparison. |
| Business Capability / [C01 业务能力详情](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-589) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/business-conformance/C01-contract.png | Fresh 1448x1086 comparison: all sections and bottom Designer CTA visible. Explicit formal-derived synthetic contract is identified; actual cap/source names and usage counts differ from Figma example. Missing metadata on other declarations stays unknown. Shared small-text and status colors include approved accessibility adjustment. |
| Agent Builder / [A03 Agent装配](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-343) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/representative-final/A03.png | Summary wraps to two lines and moves cards down; inline capability checkboxes are readonly projections, whole Business selection occurs through A05. Fresh screenshot compared. |
| Knowledge Center / [K01 知识库](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-5) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/resource-boards/K01.png | 样例记录数量、文字密度与冻结画板不同 |
| Knowledge Requirement / [K02 知识需求](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-14) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/resource-boards/K02.png | 样例状态数量与行密度不同 |
| Enterprise Capability / [I08 集成能力目录与验证](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=131-1687) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/resource-boards/I08.png | 状态徽标和样例行数略不同；不授予真实生产执行权 |
| Deployment / [P01 发布与运行](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-7) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/release-overview-browser/P01-formal-overview.png; .local/frontend-f9/release-overview-browser/P01-selected-production.png; .local/frontend-f9/release-overview-browser/P01-separated-state-projections.png; .local/frontend-f9/release-overview-browser/P01-mobile-reflow.png; .local/frontend-f9/release-overview-browser/report.json; .local/frontend-f9/release-read-state-browser/P01-channel-api-read-error.png | Actual record counts differ from specimen. Statistics have no recorded window/denominator so rate/request counts correctly show unrecorded, not fabricated example values. Module tabs and additional snapshot/policy links increase page height. Shared a11y semantic colors slightly darker; brand unchanged. |
| Runtime / [R01 业务实例详情](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=28-795) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/runtime-final-representatives/R01.png | Four authoritative state categories replace example summary labels; timeline only reflects recorded facts instead of illustrative planned events; actor-restricted actions correctly conditional. |
| My Work / [U08 全局我的工作](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=365-190) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/user/global-my-work.png | 表格与时间线实际事实密度不同 |
| Conversation / [U01 对话与交互摘要](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-807) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/user-history/U01-selected-history.png | 样例文字、币种/数量标签和文本密度不同 |
| Agent Portal / [U07 Agent 首页 Portal](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=365-52) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/user/portal.png | 动态行数/示例文案不同；Portal 高亮 Agent 首页而不是源样例中的全局我的工作 |
| H5 / [U10 H5 对话摘要](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=150-953) | PASS_WITH_MINOR_DIFFERENCE | .local/frontend-f9/user/h5-summary-approved.png | 不伪造 OS 状态栏，样例文字/字距和字段密度不同 |

Additional comparisons cover L01–L04, G01–G03, I02, R10/R13, M01/M13/M18 and key import/release dialogs. Main source reads do not imply every state received a fresh independent pixel comparison.

## ANTI-DRIFT TESTS / TEST RESULT

| Gate | Final result |
| --- | --- |
| Frontend lint | PASS |
| Frontend typecheck | PASS |
| Frontend public-contract tests |52 files /222 tests PASS |
| Production build | PASS; main862.79 KB/gzip247.48 KB, lazy BPMN575.08 KB/gzip165.69 KB |
| Production browser anti-drift |29/29 PASS; zero reported page errors |
| Anti-drift negative fixture |1/1 PASS (intentional bad UI is detected) |
| Tracked F9 browser runners | All19 `tools/frontend-f9-*.cjs` runners PASS; includes36 resource state captures, desktop/H5 end-to-end flows, imports, XLSX and actual YAML upload |
| Existing F8 interaction regression | PASS: focus/keyboard/normal+reduced motion/notifications/editor attribution/contrast/touch/320–768px layout |
| Extra release/runtime browser evidence | New TEST explicit confirmation and deny flow; P01 full projection and API-only partial-read failure; R10/R13 stored evidence/isolation PASS |
| Backend unchanged regression | Ruff PASS; mypy29 files PASS; root pytest25 PASS, including4 PostgreSQL integration/migration tests |
| S0 dependency consistency | PASS_WITH_LIMITATIONS; same4 pre-existing S0 limitations, no new one introduced |

Production guard reports: `.local/frontend-f9-antidrift/2026-09-22T04-52-04-977Z-36716/report.json` and `2026-09-22T04-52-11-344Z-55912/report.json`.

The isolated PostgreSQL rerun used only the already-cached digest-pinned image, `--pull never`, and the dedicated tmpfs test database. Its test container/network were removed afterwards; only reproducible synthetic test data was discarded.

An initial full browser rerun found an XLSX selector matching closed and open copies of a reused dialog. The test now asserts exactly one accessible dialog and scopes uploads to it; all parsing/no-write assertions remain and the complete runner passed. F8 tests now enter the formal flow tab and H5 route, preserving all original behavioral assertions. Actual touch/contrast regressions were fixed, not hidden.

## ARCHITECTURE DECISIONS / DEPENDENCIES / FILES

- Frozen product → formal Figma → implementation priority preserved. The only previously approved product-source exception remains D01 fact/readiness instead of undefined percentages.
- API/Domain boundaries remain unchanged. New code is frontend contracts, read projections, Mock commands, UI and tests. Publication confirmation is frontend-only synthetic evidence; no new production approval workflow or grant is asserted.
- Zero added project dependencies; manifests, locks, third-party pins and Backend files unchanged. YAML/XLSX support uses bounded native readers, not a new parser/ORM/middleware.
- Exact exported visual assets retain provenance in ASSET_PROVENANCE.md. Noto Sans SC is not downloaded or bundled. Shared semantic text colors were minimally deepened to satisfy the retained4.5:1 contrast check; brand #0066CC is unchanged.
- File groups: `apps/web/src/data/`, `apps/web/src/features/`, shared `apps/web/src/ui/`; `tools/frontend-f9-*`, the retained F8 interaction runner and synthetic import fixture; frontend audit/rules/map/gap/task documents.
- `docs/PROJECT_STATUS.md`, Phase3 task drafts and `spikes/**` remain untouched and excluded. `.local`, credentials, external checkouts and temporary artifacts are not committed.
- An earlier verification accidentally invoked root-level npx ESLint through a temporary npm entry; cache versus download was not established. This is recorded in the task log, not hidden or described as zero tool incidents. Project manifests/locks stayed unchanged; it was not repeated.

## REMAINING DIFFERENCES / LIMITATIONS

1. Mock/Hybrid is the complete preview mode; production identity, authorization, AI/RAG, scheduler, external API/database/channel/callback execution remain Backend gaps. API-only unsupported operations fail explicitly.
2. A02 priority is explicit read-only synthetic display metadata, not a new scheduler enum or enforcement contract. B02 free text is preserved; structural Mock candidates use confirmed commands, not claimed arbitrary natural-language AI reasoning.
3. B03 non-BPMN projection zoom/empty-history treatment, A03 wrapping/whole-Business selection, dynamic table densities, modal text height and system-font fallback differ slightly. Specific residuals are retained per board.
4. Missing dataset/history, measured request windows, import/risk/phone-verification facts show neutral unknowns; source example percentages/counts are not fabricated.
5. Import readers are intentionally bounded subsets. YAML aliases/tags/multiline scalars/external or cyclic refs, general schema composition and legacy XLS are not supported; unsafe/unsupported input is explicitly rejected.
6. Old preview storage is preserved. Existing saved v2 actors without explicit `release.publish` remain denied; no automatic privilege migration. A fresh private browser context shows the current synthetic fixture without deleting old work.
7. No fresh real OIDC browser login, enterprise provider call or production operation was performed. Code Connect and remote CI remain unverified. The >500 KB bundle warning and four pre-existing S0 limitations remain.

## LOCAL PREVIEW COMMAND / NEXT READY

`pnpm --dir apps/web dev` → `http://localhost:5173`. Default preview is Mock/Hybrid. Use a fresh private browser context to inspect current synthetic examples while preserving existing preview edits.

Ready for user acceptance of F9 within these explicit limits. Do not automatically start S1-03, backend gap implementation or the next frontend phase. No remote push.
