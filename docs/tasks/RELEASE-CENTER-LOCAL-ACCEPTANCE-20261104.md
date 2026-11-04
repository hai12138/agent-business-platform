# Release Center current-service acceptance — 2026-11-04

Task: approved CR-RELEASE-CENTER-COMPLETION A–D. Branch: `codex/release-center-20261103`.
Implementation checkpoints: `4cee0a7`, `3891707`; browser follow-up is recorded with this commit.
**Overall: FAIL (A–D is not yet complete).** The tested local Web release slice passes with the
limitations below; this is not a claim that PROD, H5 or external channels are complete.

## Authority and sources

Read AGENTS, baseline README/Source-of-Truth order, CONTEXT, PROJECT_STATUS, the active CR,
Product/Domain/Architecture/Access/UI/Frozen UI/V1 DoD/Execution baselines, release-center.v1
and the Figma implementation mapping. P0 > formal Figma > contract > code > tests > assumptions.
Use the same local manual TEST service and localhost. No PROD, external delivery, paid call,
release/v1 merge, push, PR or paused DSH suite was executed. Twenty pre-existing modified
Python/integration files and the untracked node_modules entry remain protected and unstaged.

The Human-approved 12 permissions were saved through the normal UI at policy revision 38:
all eight agent_release actions and all four conversation_channel_binding actions, TEST/all.
The role `5a7603ab-9f33-4744-8674-33ddf8b94a86` has only the approved local administrator member.
Existing permissions were preserved. Local TLS trust installation completed after the Human's
macOS confirmation; ordinary curl certificate verification returns HTTP 200. The existing Chrome
window still shows its insecure indicator; browser trust presentation is not claimed resolved.

## Retained release facts

Same Agent: `14f13701-c336-4728-a5a6-ced0bbbd9d1d` (设备报修 TEST 助手 20261031).
Same Business: `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`.

| Item | Retained result |
| --- | --- |
| Agent r5 | `91575eb5-8861-4f10-b3e3-2588b9e0b18c` |
| r5 configuration | `273ee3f7-2ecd-423b-86c5-f155b16ce604` |
| r5 content digest | `811249b6dbf34194b419855a98f8e0625206547ceaa0a022838eacf7c0ad50ef` |
| r5 deployment | `2ec9c3b8-c137-4fe2-bd5c-6f36d68f1ee5`, active r5 |
| Agent r4 | `027a585c-d1bb-40b3-ae94-c2f2d6370b53` |
| r4 deployment | `66f7392b-a8fa-4e34-8b5d-c45da84a9818`, disabled r2 |
| Web channel | `e672fa88-2c34-4e4b-9e05-8261ad473364`, enabled r5, bound to r5 deployment |
| H5 channel | `9bd3bd67-d35a-46f9-8152-ed91836db41c`, verified shared adapter, unbound/disabled r2 |

Both release preflights passed 12 checks, including separate evidence for one Query and six
Actions, current knowledge/source access, current model evidence and TEST runtime. They make
no provider request. Web routing history is create → verify → r5 → r4 → rollback r5. Disabling
the former r4 deployment does not disable its original TEST availability or rewrite its version.

The H5 bind correctly rejects `release_channel_not_declared`: all existing versions of this
Agent declare only Web. The shared adapter check alone is not H5 acceptance. A successor of the
same Agent, explicit H5 entry policy and matching test result are needed before binding H5.

## Actual browser observations

- Real administrator: three tabs, current counts, exact version comparison, candidate/preflight,
  deployment, pause/resume, Web channel create/verify/bind, r5→r4→r5 rollback and r4 terminal disable.
- Applicant A creates a conversation pinned to r5. While r5 is paused, new entry disappears and
  the existing conversation remains readable. After r4 routing, a new conversation pins r4.
  After rollback and r4 deployment disable, the old r4 conversation remains readable while a
  new conversation pins r5. Read-only database checks agree with all three version associations.
- Denied C has no portal entry and receives 403 for A's known private conversation. Applicant A
  receives 403 for release management reads; authorized TEST metadata reads still work.
- Three main-page network faults: resume, disable and H5-channel creation each reached a real
  successful backend POST, then the browser lost the response and received a synthetic 404 on
  its first receipt read. The UI retained the original request lock across reload, recovered its
  exact original receipt and produced no second write. An earlier isolated-world injection failed
  to affect fetch and resulted in an ordinary resume; it is not counted as a fault-injection pass.
- Same-path H5 rejection was repeated after the reason-code/UI fix; it now explains the missing
  channel declaration and links to configuration/testing. No false bind receipt was created.
- Desktop and 390px review: no horizontal overflow, full environment label, bounded content-height
  dialogs and visible footer. Tab keyboard switching was observed. Latest Human visual review
  remains pending; earlier synthetic approvals are not substituted.

Conversation pins: r5 `c277fb01-21f9-4193-90d7-b237d0f8aa34`; r4
`26b99ab6-3a1c-4fa6-a869-891f4113ffd8`; r5 after rollback
`9913c48f-4ec4-437f-94b9-680e854e4989`. These are empty revision-1 conversations. No natural-language
or model call was needed for routing checks; prior work-order natural-language acceptance retains
its original scope and was not rerun.

At the retained read-back: two candidates, two preflights, two deployments/seven revisions, two
channels/seven revisions, 18 receipts and 18 matching Outbox rows. Whole-table ordered fingerprints
for instances, Human Tasks, participants, Agent versions, TEST availability and knowledge publication
match their pre-run values. Original completed instance `6ee67082-49f2-4a04-80ba-f39ff9fa2c3b`
is untouched. Provider execution claims in this browser-run interval: zero.

Private evidence is retained outside Git in the local release-center browser evidence directory:
`retained-final.json`, `conversation-pins-final.json`, `preservation-before.json` /
`preservation-after.json`, original unknown/recovery snapshots, and final desktop/390px screenshots.
Intermediate screenshots with the Chrome password-save bubble or superseded modal styling are
historical observations, not final visual evidence. No secrets or generated screenshots are committed.

## Follow-up implementation and checks

Seven Web files: `data/contracts.ts`, `data/http.ts`, `data/http.test.ts`,
`data/release-center.ts`, `data/release-center.test.ts`, `features/RealReleaseCenter.tsx`,
`features/release-center.css`.

- Show the Agent name and revision throughout deployment/channel history and confirmation.
- Separate processing from unknown outcome; avoid duplicate pending warnings and retain recovery.
- Use a bounded finite 409 reason whitelist only for release-center endpoints. Raw backend text
  never reaches the UI; unrelated status/path and oversized/malformed/slow bodies keep generic errors.
- Explain H5, audience, revision and qualification conflicts with actionable Chinese copy.
- Fit release dialogs to content within viewport limits; retain internal scrolling and existing
  Designer-history bounds. Increase the environment selector width to show its full label.

All 231 Web test files / 4,081 tests pass; Web typecheck, lint and production build pass. Six new
reason/route-boundary cases are included. The build retains the existing large-chunk warning.
Exact product files were synchronized to the running Web with hashes and backups. No API change
or restart was required for these UI fixes. The 20 protected file hashes remain equal.

Earlier relevant checks remain scoped: ten Python tests and focused strict typing/lint; 15 positive
rollback-only SQL writes and five rejected storage mutations; approved eight-table installation
preserved all 220 original table summaries; pg_dump archive listing passed. No full restore occurred.

## Remaining limits and next ready

1. PROD environment bridge is unfinished code, not merely an unrun deployment. Current runtime,
   publication, provider dispatch and workflow authority remain TEST-only. No relabeling is allowed.
2. External configuration forms persist typed references, but provider receive/send, identity and
   deduplication adapters remain unfinished. Actual WeCom/Feishu application and reachable callback
   availability is pending Human input; no external connection/delivery is claimed.
3. H5 success requires a declared immutable successor and a matching test result. The current CR
   excludes added paid calls, and exact-version tester grants must be reviewed before actual save.
4. Human visual review of this actual release run is pending. Chrome's remaining insecure indicator
   is not silently treated as a clean browser certificate presentation.
5. Full backend and independent suites, live grant-revocation/CAS browser races, full backup restore,
   PROD/external E2E and new natural-language tests were not run. Earlier 20 Access skips/five fixture
   errors were caused by the absent owned DSN; the current manual DB was not used for destructive
   fixtures. Recursive Python typing retains 11 pre-existing errors in five unrelated files.
6. Paused DSH suites, historical S FAIL, open RAGFlow/dependency gates and existing acceptance
   limitations remain unchanged.

Next ready: continue the same A–D task with an H5 successor/test execution plan and environment /
external bridge implementation. This checkpoint neither starts a new business nor closes A–D.


## Same-Agent H5 preparation after the Web checkpoint

Checkpoint `2295423` retains the Web fixes and actual-service evidence above. Under approved C,
the same Agent is now frozen at r6 `e8a8de34-9ca4-4a95-925a-cd37d1290321`. Only channel intent
changes from Web to Web/H5; read-back confirms all seven capabilities and every other configuration
field match r5. Excluding this one new version, the full historical Agent-version fingerprint is
unchanged. Web remains routed to r5; r6 has no saved entry configuration and no provider call.

The browser contains an unsaved r6 entry draft for the same A/B users. The exact two existing
TEST read/test rules and one H5 Query call are prepared in the
[H5 execution review](RELEASE-CENTER-H5-EXECUTION-20261104.md). Its approval is pending because
the parent D reserves actual grants for review and excludes paid execution. Do not submit that
draft or a model request based only on elapsed time. No RAGFlow budget is renewed.

The release regression suite now parameterizes lifecycle and real ConversationService replay /
revocation behavior for Web and H5, and separately verifies that pausing Web leaves H5 admission
active without admitting an outsider. All 12 tests pass, Ruff passes, and strict focused mypy
passes for nine source files. An initial mypy invocation from the repository root produced
20 import-untyped setup errors; rerunning from the API package with the real module paths resolves
them. This is local code verification and does not replace the pending real H5 execution.
No additional product code, API restart or current-database installation accompanied these tests.
