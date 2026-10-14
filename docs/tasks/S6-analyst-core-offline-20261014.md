# S6 Analyst core offline closure

Status: **PASS_WITH_LIMITATIONS**. Base `bbb394fa32b30bfc490463c7f01e347baacb5009`;
branch `codex/deepseek-connection-20261012`. Codex owns implementation and review.

## Approved change — CR-S6-ANALYST-CORE-002

The Human approved the audit repair plan on 2026-10-14: model strategies/consumption
limits govern published Agent applications, not Business Analyst. Analyst uses the
selected model's highest supported reasoning without an invocation/financial quota.
Ownership, credential security, data egress, exact revisions, usage metering and
Human confirmation remain. No model/endpoint/pin is silently replaced.

This task permits implementation and offline validation only: no deployment, live
restart, real request, real quota/account change or automatic renewal. The previous
live window ended at 13:49:46 Beijing and is not renewed here.

## Sources and protection

AGENTS, canonical README/CONTEXT; Product/Architecture/Domain, UI/Frozen UI,
Technology/Dependency, Execution/DoD baselines; ADR 0002/0005; Analyst/model/DSH
contracts and latest records. Current Human decisions supersede older defaults.
Preserve all 31 W04 dirty paths and 66 main-repository paths, unstaged.

Read-only evidence before this task proves one real questions response (10.1 seconds,
input 9802/output 103 tokens), then second-turn timeout at 30 seconds after first
bytes but without DONE. The second trace has 1074 allow audits/no deny. No real
Proposal/confirmation/Draft closure exists. This does not prove a unique historical
bottleneck. No raw stored dialogue/provider body/credential inspection; use only
Human-supplied fictitious text for tests.

## Single writers

Root: public contracts, baseline/status/task records, isolated PostgreSQL/restart
acceptance, integration/review and checkpoints. Transport: DSH Python transport,
bridge/host runner/schema helper and corresponding tests. Backend: provider boundary,
configured-model/execution service, Analyst domain/service/context/repository and
tests. Frontend: existing interview/data components and their tests. Shared interface:
`contracts/business-analyst-core.v2.md`. No W04, DSH Core or live launcher edits.

## Acceptance and stop

Pinned DSH plus synthetic HTTP/SSE, no supplier network. Complete multi-turn questions
-> workflow/data/UI Proposal -> explicit confirmation -> same Draft revision; include
reject/modify/conflict/duplicate/unknown/cancel and read recovery. Use isolated
PostgreSQL, stop/start its disposable process and compare IDs/revisions/content hashes
without extra dispatch. Browser validation uses synthetic data only. Report behaviors
and evidence boundaries, not only totals. Prepare minimum future deployment/rollback
scope; do not execute. Stop after offline acceptance/report and Human review.

## Final per-behavior acceptance

The candidate is a clean archive of the base plus explicitly owned paths, excluding
all 31 frozen W04 paths. Tests use fictitious equipment borrowing, synthetic Key/SSE,
the real pinned DSH adapter, existing API/domain services and an actual disposable PG.
They do not read real secrets or replay historical provider bodies.

| Behavior | Result and observed evidence |
| --- | --- |
| Retain DSH | PASS; unchanged upstream `ddefc45fbc7f8e46dd73185e68295696d1297887`; no alternative provider library |
| Independent Analyst strategy | PASS; saved probe settings of 7 seconds/256 tokens and exhausted one-attempt connection allowance do not limit Analyst; two Analyst calls still execute |
| Maximum reasoning | PASS offline; actual DSH wire requests thinking enabled, reasoning max and 32768 output tokens; Analyst total 600 seconds/idle 120 seconds are technical deadlines, not financial quotas |
| Credentials/authority/ledger | PASS; existing selected registry, synthetic credential resolution, owner/egress/current checks and PG admission/claim/completion participate; no live account changes |
| Streaming | PASS; 1-byte chunks require 885 reads, 32 KiB chunks one read; both use 11 full current checks and exactly one synthetic POST; no whole-response wait for EOF |
| Metering | PASS; reasoning tokens are included in completion tokens, not charged twice; unavailable usage remains unavailable; reasoning text is not stored |
| Multi-turn context | PASS; first questions and latest answer reach second-turn context; pending Proposal is advice only, never accepted Draft; exact current message is not duplicated in wire history |
| Full Proposal | PASS; metadata, three nodes (start/human/end), three data/form fields, matching human-task configuration and an unresolved role requirement; no global role, binding, external action or publication created |
| Confirmation boundary | PASS; Draft remains revision 1 before confirmation; stale confirmation returns 409; exact repeat returns the same receipt; only revision 2 is added |
| Persistent readback | PASS; disposable PostgreSQL really restarts (postmaster start time changes), then a new application process reads API Draft/conversation/messages/Turn/Proposal with identical Draft hash, revision 2 and confirmed Proposal |
| No repeat on refresh/restart | PASS; ledger counts remain admission=3/claim=3/completion=3 (one probe, two synthetic generations); fresh readback increases dispatch by zero |
| Unknown closure | PASS; new unknown remains cancellable generating until explicit end; old failed+unknown uses explicit read acknowledgement only; both retain old receipt and require another Human send for a new Turn |
| Read recovery | PASS; lost cancellation/confirmation response does not auto-POST; confirmed Proposal with stale Draft stays locked until a matching updated Draft is read |
| Scope/race | PASS; late account/model/route responses discarded; concurrent distinct messages allow only one open Turn; cancelled results cannot create late Proposals |
| Invalid business output | PASS; real domain rejection of human workflow without matching task configuration was reproduced, then exact invalid_proposal ends failed without changing Draft or retrying; storage/authority/revision/other errors remain distinct |
| Browser | PASS in isolated synthetic Chrome: natural questions/Proposal/confirmation/read recovery; explicit unknown end/new Turn; lost-cancel recovery; historical unknown acknowledgement. External requests=0 |

The synthetic Proposal explicitly proposes applicant registration for this demonstration,
with final registration role still a pending requirement. This is a proposed design
awaiting confirmation, not an invented existing organization role. Real model behavior
for arbitrary user wording is not established by these fixtures.

## Validation evidence and limits

Ignored local evidence (repository-relative; never shipped):

- `.local/analyst-core-pg-evidence-r6/acceptance.json` and `postgres-core.junit.xml`:
  final combined test passed, including actual disposable database restart and fresh
  application-process API readback. Its sibling supervisor records three DSH processes,
  all natural exit 0. Synthetic sends=3, real supplier requests=0.
- `.local/analyst-core-20261014/.local/analyst-core-final-backend.xml`: 110 passing
  focused backend cases against final candidate. The prior isolated PG suite passed
  34 cases and an additional concurrent-message case.
- Clean-candidate platform/DSH suite: 517 passed; native DSH 96 rows and host 16 rows
  agree with expectations. These overlap and must not be added into a distinct total.
- Frontend focused suite: 260 passed; TypeScript, ESLint and Vite build passed. Build
  retains the existing large-chunk warning. Browser evidence is under candidate
  `.local/analyst-core-20261014/browser-1791959872571/` (four scenarios, screenshots).
- Exact domain-error red test failed as expected, green focused suite passed;
  `.local/analyst-invalid-blueprint-{red,green,final}.xml` retain the evidence.
- Owned Python lint/type checks, baseline validation and whitespace checks passed.
  W04 hashes were compared with the 31-file frozen manifest; none changed.

Mac sandbox restrictions require the PG client and DSH to be independently sandboxed
siblings: PG can reach only the disposable port, DSH retains the original deny-network
profile. The test supervisor forwards anonymous pipes without inspecting their payload.
Earlier harness failures (nested sandbox denial and Python generic type compatibility)
were fixed in test orchestration, not by weakening production boundaries. An incomplete
fixture also exposed the domain failure exit fixed above; no failed run counts as PASS.

Final bundle SHA-256:
`77feafa49bcef62290f5f8561cc1278103c5deeff0e396ebbb99810246768e16`.
Linux ARM/AMD are not validated by this Darwin ARM run. Browser rendering and actual
API/DSH/PG execution were validated in separate offline harnesses; this is not an
authenticated browser-to-live-supplier acceptance. The fresh-process ASGI readback
is an application persistence check, not a production process restart or deployment.

## Five statuses and next ready

- Development: complete, locally checkpointed with this record; no push.
- Offline verification: PASS_WITH_LIMITATIONS as specified above.
- Deployed: not performed; running platform files/processes were not changed.
- Real core chain: not run, not passed.
- Customer deliverable: not passed.

The sole next ready action is review of the
[minimum load plan](S6-analyst-core-minimal-load-plan-20261014.md) and its exact runtime
manifest. No automatic next phase, deployment, quota change or activation renewal.
