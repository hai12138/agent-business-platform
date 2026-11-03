# Business Designer bounded change history

Status: **PASS_WITH_LIMITATIONS**. Branch: `codex/ui-copy-cleanup-20261103`; entry `ed90198`.

## Authorized scope

Human requests fixed-height internal scrolling for the Designer left-side change history and
related change-review dialogs. This is a continuation of the UI cleanup, not a Business command.
Use B03/B05's existing structure and controls. No Figma edit, route, dependency, backend, schema,
permission, workflow or data change. Preserve every record, diff, confirmation and action guard.

Sources read: AGENTS, baseline README, CONTEXT, Project Status, previous UI-copy task record,
Product/UI/Frozen UI/Execution/DoD baselines and the B03/B05 implementation map. Apply
P0 > P1 > P2 > P3 > P4 > P5; the explicit request authorizes only bounded sizing/scroll behavior.
Reuse current task branch. Protect all 20 pre-existing Python/integration edits and node_modules;
private before hashes/evidence stay outside Git. No release merge, push, PR, reset or clean.

## Implementation and validation plan

History: 320px height, capped at half the viewport for small screens, keyboard-focusable internal
scrolling. Proposal/version-comparison, Analyst proposal, capability-change and runtime-role proposal
dialogs opt into a 680px viewport-bounded frame. Header/footer remain fixed; only the body scrolls.
The shared Modal default and existing dismiss/focus/session recovery behavior remain unchanged.

Run full Web tests because the opt-in shared component changes, plus lint/typecheck/build and baseline/
diff checks. Inspect current local-service long history and change dialogs on desktop/narrow viewports,
including scroll-to-bottom and persistent footer actions, without accepting/rejecting/saving changes.
Sync only reviewed Web files with backups; preserve runtime-only controls. Report browser evidence
separately from Human visual approval. Stop after scoped local checkpoint and handoff.

## Delivered result

- Left change history keeps all existing records in a 320px internal scrolling region; short
  viewports cap it at 50dvh. The title and “查看变更提案” action remain outside that region.
- The five change-review dialog call sites opt into a 680px frame, capped at viewport height
  minus 48px. Header/footer remain visible; the body preserves intrinsic content heights and
  scrolls as a whole, including long definition/role/dependency differences. The initial browser
  check revealed the grid shrinking the table into a nested scroller; `grid-auto-rows: max-content`
  corrected that and the same path was rechecked successfully.
- Scoped 8px scrollbars stay visible for long content. Both scrolling regions have accessible
  names and are focusable. Ordinary dialogs/drawers keep their original default behavior.
- Seven reviewed product files were copied into the existing local Web after exact comparison
  with their pre-change source. Before backups and loaded-file hashes are retained privately.
  No API restart, new dependency, business mutation or one-off-button overwrite was involved.

## Validation

| Check | Result |
| --- | --- |
| Full existing Web tests | 4,051 passed; zero failures/skips; no tests removed or weakened |
| ESLint | PASS, zero warnings |
| Typecheck and final production build | PASS; existing large-chunk advisory remains |
| Interaction AST audit | 140 handlers, 102 controls and 96 guard attributes unchanged in five TSX files |
| Current-service Designer at 1440px | 26 records retained; history 320px; total page height 9,877px → 1,350px |
| History at 390px | 320px at 873px viewport height; about 227px at 453px; final record reachable |
| Change proposal form | 680px desktop/narrow, 405px in short viewport; header/footer remain visible |
| Long version comparison | 4,221px desktop / 14,732px narrow body content scrolls within bounded body |
| Scroll/focus checks | Internal scroll reaches bottom; footer position stable; no outer dialog/root horizontal overflow |
| Existing F9 current Designer observation | Zero violations |
| Baseline validator and diff whitespace | PASS |

Browser review used current authenticated Chrome and actual retained Business revisions. Initial
captures taken before version loading finished were superseded with settled data captures. No
accept/reject/publish/model command was sent. Focusability and scroll geometry were checked through
the actual DOM; this is not a claim of physical keyboard navigation or Human visual approval.

Private evidence: `.local/designer-history-scroll-20261103/` in the original local checkout,
including before/after measurements, browser screenshots, test/build logs, behavior audit and
runtime sync hashes. It is not staged. All 20 protected dirty files remain unchanged and unstaged;
`release/v1` remains `8282895`. No merge, push or PR.

## Files and limits

Product files:

- `apps/web/src/features/BusinessDetailWorkspace.tsx`
- `apps/web/src/features/business-agent.css`
- `apps/web/src/features/AnalystProposalReview.tsx`
- `apps/web/src/features/RealBusinessCapabilityEditor.tsx`
- `apps/web/src/features/RuntimeRoleEditor.tsx`
- `apps/web/src/ui/components.tsx`
- `apps/web/src/ui/foundation.css`

Documentation: this record and `docs/PROJECT_STATUS.md`.

Sources: [B03/B05 implementation map](../frontend/FIGMA_IMPLEMENTATION_MAP.md) and the canonical
sources above. No unresolved conflict; previous lifecycle, permission and immutable-history rules
remain unchanged. The explicit user request owns this sizing/scroll correction.

Not rerun: backend/integration/model suites, other browsers, physical keyboard/screen-reader
acceptance, or Human visual acceptance. Analyst/capability/runtime-role dialog call sites share the
verified opt-in layout and passed existing component tests; their full authoring flows were not
resubmitted in the browser. No new acceptance claim for prior K01/RAGFlow work.

Next ready: inspect the updated local Designer and change dialogs. Stop at this local checkpoint.
