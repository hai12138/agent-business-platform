# CR-S6-AGENT-INTENT-REAL-001 — real model Agent intent classification (TEST)

Status: PROPOSED — awaiting explicit Human decision. Nothing below is implemented.
Requested 2026-10-15 during `LOCAL-CORE-CHAIN-RUN-20261015`: replace the empty Agent
intent binding with a real DeepSeek-backed provider so the local TEST chain can run
Agent conversation → Query/Action → Flowable → My Work.

## Current sources

- Approved CR-S5-RMD-001 A3 (2026-10-03): add `real_provider` evidence beside the
  unchanged `test_adapter`, one bounded operator-configured adapter for the existing
  Router and Analyst Ports, built-in HTTP, closed structured-response validation. Endpoint,
  credential reference, cost ceiling and allowed outbound data need an explicit operator
  decision before any real call. Real calls are never labelled `test_adapter`.
- Only the Analyst half exists, on line `codex/deepseek-connection-20261012` (`247a50f`):
  `provider_execution` ledger (0062–0064, 0071, 0072), `RealProviderEvidence` already
  admits `(agent_runtime, intent_classification)` in `provider_boundary.py`.
- Analyst-only pins: `contracts/business-analyst-core.v2.md` ("Only Analyst/platform-modeling
  may use it"); `provider_execution/domain.py` admission `pool=platform_ai`,
  `task=business_modeling`, claim `source IN (connection_test, analyst_job)`; matching SQL
  guards in 0062/0063.
- Agent `test_adapter` pins (identical on both lines): `agent/model_policy.py`
  `AgentTestModelEvidence.evidence_kind`; `model_evidence="test_adapter"` in `routing.py`,
  `runtime_composition.py`, `runtime_worker.py`, `runtime_evidence_worker.py`,
  `runtime_action_test_worker.py`; `routing_domain.py` Literals; SQL 0036 and 0040 CHECKs;
  `apps/web/src/data/agent-runtime-test.ts` decoder; `contracts/agent-runtime-test.v1.md`,
  `contracts/conversation.v1.md`.
- `main.py` composes Agent runtime with `AgentTestModelPolicies(())`; model policies are
  always `effective=false` (`contracts/model-governance.v1.md`).

## Options

**A1 — Agent real evidence kind (additive).** Admit `evidence_kind=real_provider` for
`agent_runtime/intent_classification/TEST` with the exact provider, model, policy,
destination, credential and approval references of `RealProviderEvidence`. Additive
migration 0073 replaces the 0036/0040 CHECKs with `test_adapter OR real_provider`
(restrictive down: refuses while `real_provider` rows exist). Widen the Python Literals,
version the two contracts (`agent-runtime-test.v2`, Conversation note) and let the Web
decoder show 真实模型 versus 测试适配器. Existing `test_adapter` rows, hashes and
regressions stay unchanged.

**A2 — Second consumer of the provider ledger.** Additive migration widens admission to
the exact pair `(agent_runtime, intent_classification)` and claim source `agent_intent`.
New profile `agent-intent-classification/1`: attempt limit 1, timeout 60 s, bounded
output tokens, JSON-only response. The platform builds the prompt from the trusted
`LayeredContext` only: platform policy, Agent instruction, presented capability
publication IDs with public name/kind/description, and the user message. No history,
runtime projections, Business facts, knowledge or secrets leave the platform. The
response must be `{matching_publication_ids ⊆ presented, clarification?}`; anything else,
destination mismatch or missing configuration denies. Unknown outcome fails the Turn or
Test closed with no automatic retry. Same credential, destination/TLS, egress and ledger
fences as the Analyst, through the existing direct `AdmittedHTTPStransport` (the DSH model
host contract stays Analyst-only). Update `business-analyst-core.v2.md` and
`model-configuration.v2.md` to name this second, separately profiled consumer.

**A3 — Operator configuration decision (required by RMD-001 A3).** For this local TEST
installation only: provider DeepSeek, endpoint `https://api.deepseek.com/chat/completions`,
model registry `25ed537d-1f09-479d-8f40-b37b31d99bab@10` and its existing encrypted
credential, Agent policy `cfe59a44-1f48-489f-af63-39562a673dbb@1` as the bound policy,
Public egress of fictional TEST data only, a private 0600 operator file outside the
repository, per-call and total CNY ceilings chosen by the Human (proposal: CNY 1 per call,
CNY 50 total, 200 attempts), meter-only accounting like the Analyst.

**A4 — Code line and local operation.** Implement on a new branch from `247a50f`
(`codex/agent-intent-real-provider-20261015`) in a fresh worktree; the 31 dirty files in
the existing DeepSeek worktree stay untouched. Build a new local API candidate, restart the
local API (Cursor owns it) with Agent runtime services, the turn and runtime-test workers
and an already installed local forwarding Gateway via a private `.local` launcher. Merging
the two code lines remains a later task.

Recommendation: approve A1+A2+A3+A4 together; A2 without A1 cannot record evidence, and
A1/A2 without A3 cannot make a call.

## Impact

- Domain/permissions: none new. Authorization, entry policy, Human confirmation for Actions
  and Business policies are unchanged; the model only proposes candidates that the existing
  router re-validates.
- UI: no new page; the Agent TEST and Conversation views show the evidence kind label.
- API/contracts: additive evidence discrimination; existing DTOs remain valid.
- Data: two additive migrations; no rewrite of old migrations, payloads or hashes.
- Dependencies: none new (built-in HTTP, existing pinned Gateway install).
- Security/egress: fictional TEST data to DeepSeek; minimised prompt; no reasoning text,
  provider body or secret persisted or logged.
- Operations: paid calls within the A3 ceilings; local installation only; PROD unchanged.

## Validation

Unit: prompt minimisation, subset validation, malformed/unknown/destination denial,
no-retry. Migration up/down/up on a disposable database (never port 55433). Existing
`test_adapter` and Analyst suites unchanged. Mocked provider contract tests labelled as
mocked. Web decoder tests. Local: a bounded number of real calls with ledger readback, then
browser flow Agent TEST (Query) pass → enable TEST → Portal conversation Query and Start →
Flowable instance → My Work task.

## Rollback

Remove the operator binding (back to `AgentTestModelPolicies(())`); Agent routes return the
defined unavailable gate. Migrations go down only while no `real_provider` rows exist;
otherwise they stay and history is retained. Ledger rows and evidence are never deleted.

## After approval

Update `docs/baseline/ARCHITECTURE_BASELINE.md` (models section), the two Agent contracts,
the two model contracts, this record and `LOCAL-CORE-CHAIN-RUN-20261015.md`; run
`python tools/validate_baseline.py`.
