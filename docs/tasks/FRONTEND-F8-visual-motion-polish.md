# F8 — Visual & Motion Polish

Authorized by the user's attached F8 request on 2026-09-21. Base e974f37cd39f622d4d0ac818569f52b0eafe7aa4; branch codex/frontend-f8-visual-motion-polish. Local commits only, no push.

Scope: visual audit, shared typography/layout/components, quiet CSS motion, complex screen density, H5/accessibility and screenshot QA. No new product feature, domain semantics, navigation restructure, dependency/font installation, backend/API/schema/migration, S1-03, DSH or Flowable integration.

Protected pre-existing paths: docs/PROJECT_STATUS.md, Phase 3 task docs, spikes/**. These stay outside all F8 commits.

## Checkpoints

| Stage | Result |
| --- | --- |
| F8-01 Visual Audit | 14 representative design nodes; 21 baseline viewport captures plus modal/drawer; actual Noto Sans SC confirmed |
| F8-02 Typography / Layout | Unified Figma type scale, 20px page gutter, 16px admin Card rhythm, 820px reading width and bounded context; no font added |
| F8-03 Shared Components | Shared PageHeader, grouped Card actions, table density, labels/focus, native controls, overlays and definition-list alignment |
| F8-04 Motion System | Shared 90/120/180/240ms CSS tokens; modal/drawer/menu exit lifecycle; moving Tabs indicator; keyboard, tooltip Escape and reduced-motion browser checks PASS |
| F8-05 Complex Screens | Canvas-first workbench proportions, quiet nested surfaces, existing conversation lifecycle status, BPMN view controls and scrollable palette. Generated diagram event-label DI geometry corrected; process nodes/flows and saved diagrams unchanged |
| F8-06 Responsive | 44px end-user controls, safe-area spacing, viewport-sized H5 conversation with separately scrolling history and non-overlapping composer, mobile dialogs and compact small-screen header |
| F8-07 Visual QA | 14 design comparisons / 21 viewports reviewed; 52-route + 9-flow regression PASS; backend checks unchanged (21 PASS / 4 DB SKIP); semantic contrast findings queued for final polish |
| F8-08 Final Polish | Semantic contrast corrected; solid focus outlines; Toast/IconButton/Disclosure showcase; hover-only tooltip Escape; final 21-view + 52-route/9-flow + interaction/performance checks PASS |

Evidence: docs/frontend/F8-VISUAL-AUDIT.md, docs/frontend/F8-VISUAL-QA.md and ignored .local/frontend-f8. Final status: PASS_WITH_LIMITATIONS.

Every F8 checkpoint passed frontend lint/typecheck, 12 test files / 28 tests and build. Existing backend lint/typecheck passed; regression 21 PASS / 4 database SKIP. Final browser suites: 52 routes, 9 functional flows, 21 representative viewports, normal/reduced motion and 320/390/768 user-facing layouts PASS.

Local checkpoints: F8-01 52a4833; F8-02 378951c; F8-03 7dab990; F8-04 5df65d0; F8-05 a756707; F8-06 a004ea2; F8-07 8bf23a2; F8-08 is the commit containing this final record.

No dependency/font distribution, backend/schema/API/migration, frozen architecture, permission semantics or S1-03 change. Protected pre-existing edits remain untouched and uncommitted. No push.

Limitations: installed-font portability, retained F0–F7 composition differences, no real mobile-device/screen-reader certification, no new PostgreSQL/OIDC/real-API run, retained lazy BPMN bundle warning and prior S0 infrastructure limits. These are not described as newly validated production capabilities.

NEXT READY: user visual acceptance of F8. Do not automatically begin another phase.
