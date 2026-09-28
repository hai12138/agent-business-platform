# S5 Cursor handover

Takeover date: 2026-09-28. Tool switch only. Same Epic, branch and approved decisions.
Whole-Epic acceptance remains incomplete. No push, PR or S6.

## Current HEAD

- Branch: `codex/phase4-s5-agent-runtime`
- HEAD at takeover: `b5df682e131e3a21df2e541e13a01a2cac792758`
- Ordinary Portal checkpoint: `1dc337c`
- Prior Flowable candidate-TEST checkpoint: `2dc0198`
- Local checkpoints after takeover, not pushed:
  - `ee37053` Analyst Designer node sync
  - `47f9c27` signed Action callback claim admission
  - `e9bcc99` takeover record
  - `2dc0198` candidate-TEST Flowable start and My Work complete
- Subject: `docs(s5): record verified progress and node-sync approval stop`
- Index: empty at takeover. No reset, clean, or blanket stage.

## Conflicting writers

No pytest or vitest process was running against this repository.
Unrelated processes remain: a Vite dev server for `apps/web` on `127.0.0.1:5173`,
idle Codex computer-use Node processes, and Python services for a different project.
They were not stopped. Shared PostgreSQL tests stay serial with existing fixtures.

## Workspace classification

Protected, leave unstaged:

- `docs/PROJECT_STATUS.md`
- `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`
- `docs/tasks/PHASE3-SPIKE3-keycloak-platform-user-casbin.md`
- all 29 untracked paths under `spikes/`

These are the original 32 protected paths. Do not stage, overwrite or discard them.

S5 work already in the tree, not yet a finished release:

- Modified Action execution/domain/repository wiring for TEST-claim admission.
- Untracked Agent runtime Action test domain, admission, worker, repository and migration `0045`.
- Untracked Gateway forwarding tracers, including the admission integration test.
- Untracked Analyst frontend data/features and the typed Designer sync module.
- Small unstaged Blueprint v3/v4 frontend decoding, Mock lock callback and Designer/Analyst UI hooks.
- `docs/tasks/S5-agent-runtime.md` already records the approval stop. It is task evidence, not one of the 32 protected paths.

## Approved decisions already in force

- CR-S5-001 A1+A2, 2026-09-24. TEST publication, finite actions, owner-only Conversation.
- CR-S5-002 A1+A2, 2026-09-24. Opt-in Blueprint v4 authorization requirements are not grants.
- Node sync, 2026-09-28: synchronize an Analyst-origin Mock Draft's existing node name,
  execution mode and existing Rule reference into the typed definition, BPMN name and display
  projection. Do not grant a role, infer a Rule, or expand Backend, permission or binding semantics.

## Gateway pins

- Gateway 1.0.0 artifact `5cfca802049b97a5decf147d247efb6d099cc40847fd6e60f787509cd5ec27a9`
  stays in `services/dsh-gateway/artifact.lock.json`.
- Forwarding 1.1.0 artifact `49faffa334389029be1de42946a1ae73fe130cd08ea509bc01384555461163fc`
  and payload `fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05`
  stay in `services/dsh-gateway/forwarding/artifact.lock.json`.
- DSH Core source pin remains `ddefc45fbc7f8e46dd73185e68295696d1297887`. Do not edit DSH Core.

## Verified red and green at takeover

`apps/web/src/data/business-structured-mock.test.ts` was re-run. It is not the previously
reported round-trip failure.

- GREEN: explicit Designer node name/mode round-trip through the next Analyst confirmation.
- RED at takeover: changing `roleRef` through the bounded node-edit command resolved and
  wrote a new revision. The approved command must reject that with `unsupported` and leave
  the Draft unchanged.
- After the bounded rejection was added, the frontend unit suite passed:
  **372 tests / 67 files**. `tsc --noEmit` passed. Browser/H5 was not re-run in this takeover.

`services/dsh-gateway/forwarding/test_agent_runtime_action_admission_integration.py`
was executed against disposable PostgreSQL and the pinned forwarding install
`.local/s5-forwarding-review-fixed-install` (payload hash matches 1.1.0; not committed).
Result: **1 passed in 14.86 seconds**. The Action-only delivery file's confirmed dispatch
then required the same admission port. After wiring that port into the success path and the
opt-in runtime graph, a serial rerun passed **9 tests in 73.50 seconds**: 6 delivery,
1 admission, 2 runtime composition. The Workflow port in those tests remains synthetic.
This is not Flowable E2E or whole-Epic acceptance.

## Unfinished Epic path

1. Typed Designer node-field sync for the approved Mock command is in the working tree and unit-tested.
2. Trusted callback admission for the confirmed Action TEST path passed on the pinned Gateway.
3. One real Flowable Runtime Agent gate is in
   `services/dsh-gateway/forwarding/test_agent_runtime_flowable_e2e.py`.
   It keeps the synthetic Port tests unchanged. It requires `S3_FLOWABLE_URL` exactly
   `http://127.0.0.1:18090/flowable-rest/service` plus user/password, and `S5_FORWARDING_INSTALL`
   pointing at the pinned 1.1.0 install. It does not start or delete Compose.
   Verified once: **1 passed in 11.45 seconds**. The path is published start capability, exact
   Agent version, candidate TEST conversation, router, Human confirmation, pinned Gateway,
   real Flowable start, My Work task, one complete action, current receipt and timeline.
   Replay of the Gateway callback and both engine commands does not add another instance or task
   effect. That file is still the candidate-TEST plus My Work complete path.
4. Ordinary Portal entry is a separate gate,
   `services/dsh-gateway/forwarding/test_agent_runtime_ordinary_flowable_e2e.py`.
   It requires the same Flowable URL, credentials and pinned forwarding install.
   Verified after lint: **1 passed in 34.40 seconds**. Matching selected-query TEST evidence
   and explicit availability precede normal `runtime` conversations. The starter cannot use
   candidate TEST entry. Start and Task Action are separate confirmations, Gateway deliveries
   and Flowable commands. My Work and the reviewer Conversation share one Human Task.
   Query, Start and Task receipts are distinct. Model quality remains NOT_VALIDATED.
5. Business Analyst browser through Frozen Version. Re-run this round on snapshot `5ba2ae5`
   at `http://127.0.0.1:18083` by `tools/frontend-s5-analyst-api.cjs`. Synthetic reader,
   disposable PostgreSQL, and `test_adapter` only. Model quality remains NOT_VALIDATED.
   Conversation `9072dc96-b96d-4b43-aa3b-6f7d889733f3`, business
   `3af46f56-2087-4a8b-a265-df3e7b5cc17b`. The 5173 preview was not this proof.
6. Procurement, work-order and 剧场巡演道具交接 share
   `test_newly_authored_businesses_share_real_capability_runtime`. The exception matrix is
   recorded in `docs/tasks/S5-agent-runtime.md`. This round: 34 passed in 69.91s.
7. Ordinary Runtime Agent browser evidence is
   `services/dsh-gateway/forwarding/test_ordinary_runtime_browser.py`. Desktop starter and
   reviewer are separate browser contexts. Start and Task confirmations are page requests.
   The dedicated run passed in 83.58s with pending labels before succeeded, one shared Human
   Task, and Timeline events. H5 shows the start offer and does not confirm. The page retries
   the receipt until the worker stores it.
8. This round's regression is recorded in the task file. Historical greens are not that run.
   STATUS is PASS_WITH_LIMITATIONS. No S6, push or PR.

B02 header entry now says 「打开业务设计器」 and only navigates to the current draft. The
behavior test is `apps/web/src/data/business-designer-entry.test.ts`.

Live Figma for this continuation was read for B02 `9:9` and B03 `9:10` in
`P3nNWP4bZcvk4AezStR52E`, with screenshots. No page or Figma file was edited. The Runtime
browser loop, three-business matrix and this round's regression are recorded on `5ba2ae5`.
Do not start S6.

## Acceptance checklist still required

- Public tests keep their assertions.
- `test_adapter` language output is not model-quality acceptance.
- Gateway transport success is not Business Action success.
- Mock browser flow is not real Agent or Flowable E2E.
- Lifecycle SSE is not token streaming.
- Approval, configuration, a passing test, publication and enablement stay separate.
- Final handoff is `PASS`, `PASS_WITH_LIMITATIONS` or `FAIL`. Incomplete work stays `FAIL`.

## Isolation

- Disposable PostgreSQL fixture only. No production database, down migration or customer data.
- PostgreSQL suites run one at a time.
- Gateway 1.0.0 and forwarding 1.1.0 artifacts stay distinct.
- No secrets, `.local` evidence or machine-specific paths are committed.
