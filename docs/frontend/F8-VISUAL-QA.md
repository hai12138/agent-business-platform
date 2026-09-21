# F8 — Visual & Motion QA

2026-09-21. Baseline e974f37; Figma P3nNWP4bZcvk4AezStR52E. This is a visual polish comparison, not a pixel-perfect or full accessibility certification.

## Evidence and method

- Main agent inspected the 14 Figma screenshot/context nodes listed below and actual before/after browser screenshots.
- Browser: installed Microsoft Edge / Playwright, Windows. Desktop 1586×992, laptop 1280×900, H5 390×844.
- tools/frontend-f8-qa.cjs records 21 representative viewport captures, computed styles and CDP-rendered font evidence, plus settled modal/drawer screenshots.
- Ignored local evidence: .local/frontend-f8/before, interim, after. Screenshots and generated reports are not committed.
- tools/frontend-f8-interactions.cjs checks observable keyboard, focus, motion, H5 and canvas behavior. Existing tools/frontend-qa.cjs was run unchanged.
- Font actually rendered: installed Noto Sans SC, not a downloaded web font. Portability still depends on the existing approved fallback stack.
- Figma recursive motion contexts 9:2 and 36:807 contained no animation nodes. Timing follows the user's explicit F8 specification, not invented Figma keyframes.

## Figma / browser comparison

| Screen / Figma node | After review | Retained difference |
| --- | --- | --- |
| Dashboard / 9:2 | 20px content gutter, shared icon/title alignment, 18/28 Card titles, compact metrics and 40px table header | Existing readiness-based cards and sparse fixtures are not Figma's multi-panel percentage dashboard |
| Users / 9:8 | Bounded search, 38px controls, aligned actions, compact table | Existing columns/actions and lack of side context retained |
| Organization / 36:187 | Grouped header actions, readable tree and membership region | Existing organization selection structure retained |
| Business list / 9:3 | Consistent header, filter, status and row density | Existing list composition and two entry actions retained |
| Interview / 9:9 | Clearer labels and feedback, canvas-first three-column proportions | Existing form-driven interview, not an additional chat product |
| Designer / 9:10 | Wider canvas, compact rails, view zoom/fit controls, single-line event labels outside connectors, scrollable palette; bpmn.io visible | Actual editable BPMN remains different from illustrative Figma swimlane artwork |
| Agent Builder / 28:343 | Wider assembly region, quieter nested cards, unified tabs | Existing stacked navigation and assembly semantics retained |
| Knowledge / 9:5 | Shared compact table and controls | Existing catalog rather than new detail panels |
| Deployment / 9:7 | Top-aligned work regions, compact table, aligned card headings | Sparse preview deployment history retained |
| Runtime / 28:795 | Readable timeline and bounded context, two-column definition list | Existing runtime facts and terminology unchanged |
| Global My Work / 365:190 | Consistent tabs/table and usable H5 wrapping | Existing table, not a newly invented multi-pane work center |
| Conversation / 36:807 | Stable status line, existing lifecycle-driven message/tool entry, bounded composer/history | Existing scenario selector remains a preview control |
| Agent Portal / 365:52 | 820px reading region + bounded 370px context; nested surface hierarchy | Existing available-Agent table and access-context cards retained |
| H5 / 150:953 | 16px gutters, 44px controls, safe-area support, independently scrollable conversation history | /h5 remains the existing portal alias; /conversation/agent1 is the conversation comparison route; no OS status bar imitation |

No navigation, information architecture, permission semantics, business state model or backend contract was changed to make screenshots resemble illustrative content.

## Measured shared improvements

| Measurement | Before | After F8-06 |
| --- | --- | --- |
| Dashboard content left edge | 218px | 214px (194px sidebar + 20px gutter) |
| Admin Card padding | 20px | 16px |
| Card section heading | 15/24 bold | 18/28 bold; compact workbench subheading uses 15/24 medium |
| Table header | 46.5px | 40px |
| Single-line table row | 49px | 48px |
| Form label | Regular/inherited line-height | 12/20 medium |
| H5 primary control | 38px | At least 44px |
| Dialog / drawer | Immediate | 180ms / 240ms enter, 120ms / 180ms exit |

## Verification at F8-07

- 21 representative viewport captures: no document overflow, no browser page errors.
- Existing browser regression: 52 routes and 9 flow groups PASS, including user/membership, business draft/publish, Agent assembly, testing/promotion, knowledge, Conversation action/dynamic form/error/retry/approval and responsive checks.
- F8 browser checks: modal enter/exit/Escape/focus restoration, menu arrows/Home/End/Escape, tabs Home/End, tooltip dismissal, native dialog background isolation, reduced-motion dismissal, canvas zoom/attribution, H5 touch size/composer visibility PASS.
- Frontend lint/typecheck: PASS; 12 test files / 28 tests PASS; production build PASS at every completed checkpoint.
- Unchanged backend Ruff/mypy PASS (29 source files); pytest 21 PASS / 4 SKIP. PostgreSQL integration/migration tests were not re-run: no test database configured for this visual-only task.
- Dependency consistency validator PASS_WITH_LIMITATIONS with the same four S0 infrastructure limitations; no new dependency or lock change.

## Final-polish findings

F8-07 found small-text contrast below 4.5:1 for existing green 4.13:1, red 4.26:1 and amber 4.29:1 tones on their tinted backgrounds. F8-08 will darken those semantic foreground tokens while retaining hue and brand #0066CC, and verify actual computed colors. The translucent keyboard outline will also become a solid brand outline.

Overlay screenshots initially caught mid-entry frames. The audit runner now waits for finite dialog animations and captures the visible viewport; full-page screenshots are unsuitable for judging fixed native backdrops.

## Performance / limitations

F8-06 build: main JS 386.59KB / gzip 114.69KB; shared CSS 35.21KB / gzip 7.84KB; lazy BPMN chunk 574.96KB / gzip 165.65KB. Baseline: 383.52/113.80, 17.12/4.45, 573.78/165.17KB respectively. No motion library, per-frame JS loop, or animated width/height/top/left was introduced. Tabs measure only selection/resize; overlay completion follows CSS animations.

Retained limitations: no bundled production CJK font; no real iOS/Android or screen-reader device certification; no browser OIDC re-login or production API smoke in this visual task; unchanged lazy BPMN chunk warning above 500KB; existing F0–F7 composition/API gaps remain registered and out of scope.
