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
| F8-08 Final Polish | Pending |

Evidence: docs/frontend/F8-VISUAL-AUDIT.md and ignored .local/frontend-f8. Final QA will be recorded in docs/frontend/F8-VISUAL-QA.md. Current status: IN_PROGRESS.
