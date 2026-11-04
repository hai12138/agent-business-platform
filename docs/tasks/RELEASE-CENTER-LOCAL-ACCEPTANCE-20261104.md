# Release Center current-service acceptance — 2026-11-04

Task: approved CR-RELEASE-CENTER-COMPLETION A–D. Branch: `codex/release-center-20261103`.
Implementation checkpoints: `4cee0a7`, `3891707`; browser follow-up is recorded with this commit.
**Latest: PASS_WITH_LIMITATIONS for the local Web/H5 portion**, which the Human explicitly
selected after reporting no external test application. Full A–D remains incomplete: PROD runtime
and external adapters are unfinished. The Web checkpoint and its then-FAIL overall assessment
below remain historical evidence; the appended H5 execution supersedes its H5/visual pending items.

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

## Approved H5 execution and same-path repairs

The Human approved the exact [H5 plan](RELEASE-CENTER-H5-EXECUTION-20261104.md), confirmed the
three earlier actual release screenshots, and requested completion of the local portion because
no external test application is available. This does not close the whole A–D/V1 scope.

| Item | Final current-service fact |
| --- | --- |
| r6 version / digest | `e8a8de34-9ca4-4a95-925a-cd37d1290321` / `ae57fc280c59fc6e86ecd50aeda585c98ae1616fa5153fad2851efa793397c6a` |
| r6 entry | `66178756-3b32-4600-bbc0-732489dbd7c8` r1; A/B only; Web/H5; enabled from A's passing H5 result |
| Exact tester rules | Policy 39; r6 appended to the two existing TEST read/test resource lists; other six rows and A/B membership unchanged |
| H5 Query claim / result | `1cf5c275-9f9f-4b4c-b96f-63987c6bf414` / `f895559e-e40f-4496-8c97-ab7bfcb68a9d`, passed |
| Candidate / preflight | `9d5605b4-e6e5-4397-b1aa-ad33e878980a` / `694b0f8b-0910-490d-89e9-b3bfad68e360`; 12/12 passed |
| r6 deployment | `c2078d67-1029-4bf2-8f75-12884664dd87`, active r3 after real pause/resume |
| H5 channel | `9bd3bd67-d35a-46f9-8152-ed91836db41c`, enabled r3, bound r6 |
| Web | Existing r5 deployment r5 and Web channel r5 unchanged |

Natural-language input was exactly “请查询我的设备报修工单，告诉我当前处理状态。” The selected
Query returned four A-owned r26 instances (`17244353…`, `816f112f…`, `a78dc309…`, `d90af540…`),
all with completed workflow and business status. One provider call recorded 599 input / 49 output
tokens and CNY0.01, below the verified CNY2.11 ceiling. Provider claim
`bc78188c-d861-4534-8bf3-3f3802210d03` has a passing completion. Accepted/unknown interim views
were recovered by reading the same claim; no model retry or new claim was used.

A created ordinary H5 conversation `9d54af67-a6d2-4f0a-a984-e5f2d18a7bb5` and asked
“报修单提交后由谁处理？请按知识库原文回答。” The actual answer quoted the complete published
116-byte r3 source, including the Markdown heading, with publication/source identity and SHA-256.
Its body is “报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。” This used the platform's
published-original reader and zero additional provider calls. It does not claim a new RAGFlow
search. H5 pause removed new admission while the existing answer remained readable; Web still
offered r5. After resume, a new empty H5 conversation `b21e9830-ca36-4c80-9acb-99a439f05676`
pinned r6. C saw no H5 entry and received 403 for A's known private conversation.

The existing Business r26, its seven capabilities, knowledge r3 and model policy are reused.
Previously passed action/completion, ordinary-chat and cross-person tests are not rerun or
relabeled as r6/H5 action coverage. This continuation performs no Business command.

### Problems found and repaired

1. Portal mount queued identity, all authorized history and entry-discovery reads together.
   Development remounts left abandoned reads in the server's authorization queue; browser timing
   observed 15-second timeouts. `RealOrdinaryConversation.tsx` now verifies each read sequentially
   and checks whether the mount is still active before starting the next expensive read. It keeps
   all owner/current-authority checks and the HTTP timeout. Three deferred-read regressions verify
   abandoned identity/history and successful ordering. No backend permission or contract changes.
2. At 390px, the H5 composer put the hint and 84px send button together in an 84px column,
   squeezing the hint vertically. `user-side.css` now puts the button beside the input and the
   hint on the next full-width grid row. Final measurements: viewport/scroll width 390/390,
   composer height 106px, hint 358×18px, button 84×44px.

Both product files were backed up and hash-synchronized to the running Web. Current-service
portal, H5 open/knowledge/reload, Web entry, paused old-history and denied-user paths were repeated
after the fixes. No API restart or database installation was needed. The original failed snapshots
and squeezed screenshot are retained as historical evidence, not final visual approval.

### Final checks and preserved limits

- Web: 231 files / 4,084 tests; typecheck, lint and production build pass. The CSS follow-up was
  rebuilt and browser-verified; the existing large-chunk warning remains. The earlier 12 Python
  release regressions and SQL checks retain their stated scope; no Python code changed here.
- Six ordered historical fingerprints match: runtime instances, Human Tasks, participants,
  Agent versions, knowledge publications and prior availability (excluding only the approved new
  r6 availability). Original `6ee67082…` remains completed and untouched. Twenty protected dirty
  file hashes match; generated evidence, node_modules and credentials remain unstaged.
- Final release storage: three candidates, three preflights, three deployments/ten revisions,
  two channels/eight revisions, 24 receipts and 24 Outbox rows. Provider claims increase by one
  (91→92); content-provider completions remain three. No extra RAGFlow budget or Analyst call.
- Human visual passes the earlier desktop rollback, narrow version comparison and H5 negative
  dialog. On 2026-11-04 Human explicitly confirmed “人工视觉通过” for the actual r6/Web r5
  binding (`h5-r6-bound-desktop.png`) and repaired 390px answer/composer
  (`h5-knowledge-fixed-390.png`). These two pending visual items are closed.
- Not rerun: whole backend/independent suites, live grant-revocation/CAS races, full backup restore,
  paused DSH, historical failed S, H5 action lifecycle/ordinary-chat, PROD/external E2E. Original
  dependency/security limitations and Chrome's insecure indicator remain; no gate is relabeled.

Private evidence: `h5-query-facts.json`, `h5-retained-final.json`, `h5-preservation-before.json` /
`h5-preservation-after.json`, the H5 pause/resume/denial snapshots and `h5-knowledge-fixed-390.png`
in the existing local release-center browser directory. No generated evidence is committed.
Next ready: the selected local portion has no remaining visual-review item. External/PROD work
needs its own remaining implementation and real targets. Stop after this local handoff;
no release/v1 merge, push or PR.

### Visual approval follow-up

This follow-up changes four documentation files only, based on the Human's exact screenshot
confirmation; product checkpoint `a80a847` and all execution results are retained. Baseline and
diff checks pass; the 20 protected file hashes are unchanged. Product suites and browser flows
are not rerun for this evidence-only update; no service restart, database write, model call or
new scope is needed. No source conflict or frozen-rule change. The local overall status remains
PASS_WITH_LIMITATIONS because the separately recorded implementation and validation limits remain.
