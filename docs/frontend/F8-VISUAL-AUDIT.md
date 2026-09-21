# F8 — Visual audit before implementation

Date: 2026-09-21. Baseline: e974f37cd39f622d4d0ac818569f52b0eafe7aa4.
Figma: P3nNWP4bZcvk4AezStR52E. This audit was written before changing application CSS/components.

## Evidence and scope

Read-only design contexts and screenshots were retrieved directly for all representative nodes below, plus foundations 5:4. Browser screenshots/computed styles are in ignored .local/frontend-f8/before. The audit runner captured 21 route/viewport combinations and separate modal/drawer states using the existing Edge/Playwright runtime. No page errors or horizontal overflow occurred at baseline.

The native browser-control runtime failed its Windows sandbox ACL initialization. Project-local browser QA uses the already available Playwright runtime; no package/browser installation or machine configuration change.

F8 does not fill existing feature gaps or recompose navigation. Different sample counts, missing F0–F7 specialized panels and frozen-domain exclusions are not CSS defects. In particular, no completeness percentage or new business rule is introduced from older illustrative boards.

## Typography evidence

Figma: Title 28/40 700; Heading 18/28 700; Subheading 15/24 500; Body 13/22 400; Label 12/20 500; Caption 11/18 400. Letter spacing 0, Noto Sans SC.

Browser CDP CSS.getPlatformFontsForNode confirms locally installed Noto Sans SC (isCustomFont=false): title/Card heading Bold, navigation and label Regular, table header Medium. Thus the actual local font is present; the previous handoff's fallback limitation describes portability, not this machine's title rendering. No font files are copied or distributed.

Observed: h1 is already 28/40 700; Card headings are 15/24 700 instead of the Figma 18/28 hierarchy; labels inherit 22px line-height and weight 400; th inherits 22px plus 24px padding and renders 46.5px instead of intended 40px. Existing native field controls are 38px. These shared typography/density issues are higher priority than page-level tweaks.

## Representative comparison

| Screen / node | Figma expectation | Current / observed difference | Root cause / affected shared component | Fix strategy |
| --- | --- | --- | --- | --- |
| Dashboard 9:2 | 56px topbar, 194px nav, clear heading, compact metrics/cards | Shell dimensions match; content starts x218 rather than x214; metrics and headers have loose rhythm | ContentLayout 24px vs 20px; Card headings/density | Semantic page/card spacing tokens; restore heading hierarchy |
| Users 9:8 | Compact enterprise table, secondary filters, clear state/actions | Header 46.5px; two-line rows ~69px; filter spans almost whole width; actions visually weak | Table cell inherited line-height/padding; FilterBar flex:1 | Shared density, bounded search width, consistent row focus/hover |
| Organization 36:187 | Tree + member context, grouped actions, readable hierarchy | Card actions distributed across entire width; empty region over-tall | Card renders Fragment actions as direct flex children; Empty padding | Group header actions; compact contextual empty state |
| Business list 9:3 | Primary list with quiet hierarchy | Same table/header rhythm problems; duplicate blue actions compete | PageHeader/actions and Catalog table shared styling | Align header/control size; keep existing actions and information structure |
| Interview 9:9 | Three clear work regions, compact form/feedback | Labels and feedback are visually undifferentiated; nested empties dominate | Field and Alert typography, builder-grid proportions | Fix shared label/help scale and contextual panel rhythm |
| Designer 9:10 | Largest space for canvas, compact side panels; clear selected node | Canvas centered and watermark visible; panels nearly as wide as canvas; palette heavy; event labels wrap | Generic builder-grid ratio; native BPMN styles | Workspace grid token, palette framing, text/selection styling without model changes |
| Agent Builder 28:343 | Distinct capability chooser/router/checks | Large vertical gap from stacked nav/Tabs; nested card outlines dominate | Tabs margins and nested Card treatment | Shared tab rhythm; restrained nested surface treatment |
| Knowledge 9:5 | Compact list and clear version states | Same catalog density and native control inconsistency | Table/FilterBar/Badge | Fix shared components; do not add omitted product panels |
| Deployment 9:7 | Dense three-column workspace, stable selected details | Larger text gaps/panels; action detail spacing uneven | Shared Card/record-details/stack | Consistent panel density, contextual selected-row feedback |
| Runtime 28:795 | Timeline + aligned key/value summary | Details are a tall single column; timeline border stretches unnecessarily | record-details and grid stretch defaults | Shared definition-list alignment and top-aligned detail grids |
| Global My Work 365:190 | Readable tasks, clear status and actions | Existing simpler list composition retained; large empty-page effect with one row | Sparse fixture, no new functionality allowed | Polish existing table/tabs/dialog, not invent data or panels |
| Conversation 36:807 | Calm message/card rhythm and composer | Empty panel very tall; message/state insertion abrupt; composer spacing loose | Fixed min-height and no entry/status tokens | Existing lifecycle-driven opacity feedback; compact composer; keep contract unchanged |
| Agent Portal 365:52 | 820px main panel + contextual side cards | Main 820px honored; right column can expand too far; nested borders heavy | Unbounded right fraction in detail grid | Cap reading/detail widths; shared nested card treatment |
| H5 150:953 | 16px margins, large touch targets, bottom composer | Existing /h5 is portal; mobile conversation is comparison route; bottom bar lacks safe-area handling | Multiple media rules, desktop controls remain 38px | Single mobile polish layer; 44px touch targets, safe areas, stable composer; no route changes |

## Cross-cutting component audit

| Concern | Evidence | Shared fix |
| --- | --- | --- |
| Width / height / density | 820px main detail exists; right context expands; 38px controls and 46.5px table header | Tokenize reading/context/page widths and control/table heights |
| Alignment / spacing | 20/24px page differences, 20px Cards vs Figma 16px admin cards, fragmented action group | Shared layout and CardHeader action wrapper |
| Form / native controls | Raw select arrow/file button; labels Regular; error rows appear without space | CSS-native styling, label scale, helper/error slot, aria-invalid association |
| Modal / Drawer | Correct native focus trap; instant open/close; 2px backdrop blur | Short opacity/scale or translation; lighter backdrop without blur; preserve native dialog |
| Button / menu / tabs | Only button background and switch thumb transition; tabs switch underline abruptly | Unified state tokens; keyboard-safe menu; transform-only tab indicator |
| Border / shadow | Correct light border color; nested cards over-boxed; menu and modal share heavy shadow | Surface hierarchy and separate quiet overlay shadows |
| Status / empty/loading | Fixed badges and broad empty padding; skeleton animates background-position | Stable line boxes, compact empty, compositor-friendly loading feedback |
| Responsive | No overflow in baseline; long mobile portal; compositor not safe-area aware | Touch-size/safe-area polish without changing information architecture |
| Motion | Figma 9:2 and 36:807 recursive motion context returned nodes:[] | No exported keyframes to reproduce. Implement only the user's explicit F8 micro-interaction specification |

## Ordered work and validation

F8-01 audit → F8-02 typography/layout → F8-03 shared components → F8-04 motion → F8-05 complex screens → F8-06 responsive → F8-07 visual QA → F8-08 final polish.

Each checkpoint must pass unchanged lint/typecheck/test/build. Keep 28 existing tests; add browser-visible motion/focus/reduced-motion checks. Compare the same representative routes/viewports after changes, retain local evidence, and report actual bundle delta. No new dependency/font/backend change; bpmn.io attribution must remain visible.
