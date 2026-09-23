# GATE-DSH-01 — Reproducible Gateway and Runtime Boundary

Start: S4 `e27eda48279de3caaaf5e4828b78d2582d6c031c`.
Branch: `codex/gate-dsh-01-reproducible-gateway`.
Status: PASS — GATE-DSH-01 acceptance complete on 2026-09-23; bounded Gate, not PROD approval.

The explicit task authorizes formal Gateway/Adapter/wire/build/test/provenance work only.
Keep DSH `dsh-v0.1.6-alpha.2`, commit `ddefc45fbc7f8e46dd73185e68295696d1297887`, Core untouched.
No S5, Agent Builder/Router/Conversation, new production dependencies, S1–S4 domain changes,
Figma changes, push or PR. Existing Business Capability Query/Action schema remains unchanged.

Start gate read: AGENTS, canonical baselines, CONTEXT/PROJECT_STATUS, ADR 0001–0007, Phase 3
DSH records, S4 acceptance, contracts, gateway placeholder, manifest/license/notices. Apply
P0 > Figma > contracts > code > fixtures > assumptions. Exact source/tag verified; upstream clean.
All 32 pre-existing dirty/untracked files are protected, hashed and remain unstaged: PROJECT_STATUS,
two Phase 3 task records and spikes. Third-party checkout/artifacts stay under ignored `.local`.

User confirmed tests through build/verification CLI, standalone HTTP/SSE Gateway, public
DshRuntimeAdapter and S4 Provider/runtime seam, with unchanged regressions; no private internals.

## Checkpoints

1. Deterministic archive, source/lock/runtime provenance, independent rebuild and standalone health.
2. Versioned fail-closed wire, signed execution context, real ToolRuntime Query/Action/structured
   result, lifecycle SSE, error/empty/timeout/soft/hard cancellation and isolation.
3. Platform Adapter normalization and S4 public runtime compatibility; existing SDK contracts.
4. Inventory/notices, installation/runbook, regression, core/protected-work checks and local handoff.

Package direct ToolRuntime public entrypoints as independently runnable JavaScript; no tsx at
runtime. Only existing locked build tools may be used. Agent-session and true token-delta behavior
are not inferred from this gate. Any new dependency or frozen-boundary conflict requires a stop.

## Artifact and reproducibility evidence

Implementation checkpoint: `85510b0` (local only). Artifact:
`platform-dsh-gateway-1.0.0-dsh-0.1.6-alpha.2.zip`.
SHA256: `5cfca802049b97a5decf147d247efb6d099cc40847fd6e60f787509cd5ec27a9`.
The reviewed pin is `services/dsh-gateway/artifact.lock.json`; payload manifest digest observed
from the independently installed health endpoint is
`074473f0f6bd1875a9cb305b832ca79add0915eae3b675910295af65989d831b`.

Two clean builds on 2026-09-23 at 11:15:11.059763 UTC and 11:15:13.823500 UTC produced identical
archive bytes/digests. First: existing verified official checkout + explicitly acquired tools.
Second: independent Git clone (no hardlinks, clean pinned checkout) + tools reinstalled OFFLINE
from the verified archives. No node_modules exists in the second source checkout. Runtime uses
only the installed bundle + Node; no tsx, global npm modules, source patch or hidden cache.
Canonical ZIP metadata excludes wall-clock time; separate build receipts retain actual timestamps.

Ignored local evidence: `.local/dsh-gate-01/release-a/`, `release-b/`, `verified-install/`,
`build-tools/`, `offline-tools/`, `rebuild-source/`, `contracts-final.xml`, `workflow-regression.xml`.
These are evidence locations, not committed artifacts or a remote artifact registry. Commands and
delivery prerequisites are in `services/dsh-gateway/README.md`. The artifact pin test compares
newly rebuilt bytes against the committed SHA, not just two mutually equal unpinned builds.

## Gate acceptance matrix

| Requirement | Result / evidence |
|---|---|
| 1 Frozen source | Exact official tag and commit checked before/after each build |
| 2 Core integrity | Both checkouts `git status --porcelain` empty; no tracked or untracked Core diff |
| 3 Independent artifact | Canonical JS archive; installed outside source/node_modules; health=ok |
| 4 Recorded SHA | Artifact pin and THIRD_PARTY_MANIFEST agree with actual downloaded/build bytes |
| 5 Rebuild | Separate source/output/tools directories, byte-identical; offline tools restoration |
| 6 Wire frozen | `contracts/dsh-gateway.v1.md`; platform-owned v1, no private SDK types |
| 7 Query / Action | Real DSH ToolRuntime through standalone HTTP/SSE and platform Adapter |
| 8 Structured / empty / error | Native tool value/null/error; no prose parsing; safe error normalization |
| 9 Timeout / cancel | Request timeout distinct from Gateway kill deadline; soft/hard cancel and isolation |
| 10 Streaming | Ordered accepted/running/completed; lifecycle only; no token-delta claim |
| 11 Fail closed | Bad identity/signature, malformed wire/tool input, unknown capability/tool, bad SSE |
| 12 Domain separation | Only worker imports public DSH package roots; no S1–S4 Domain edits |
| 13 S4 compatibility | Real PostgreSQL/Casbin/admission/egress/ledger, DshCapabilityProvider, current revocation |
| 14 Delivery/legal | Explicit build/install/run/health/test commands; exact 13-package MIT closure/notices |

## Validation

- Gate: **27 PASS in 20.13s**, no skips. Includes canonical fixed-SHA rebuild, offline installer
  rejection before extraction (wrong SHA / changed payload), process interruption recovery to unknown,
  concurrent cancellation isolation, 5 malformed-stream negatives and real S4 Query/Action dispatch.
- Unchanged backend/guardrails: **822 tests PASS**, real isolated PostgreSQL enabled. Full suite ran
  serially before Gate S4 tests; original assertions and fixtures were not edited. Collection count
  independently confirmed. Static guardrail test repeated after accurate Gate pin reporting update.
- Frozen upstream SDK: **94 PASS / 3 files / 4.70s**, original protocol/client/server suites.
- Frontend: **285 PASS / 62 files**, lint/typecheck/build PASS. Existing >500 kB chunk warning remains.
- Backend lint + Gate lint PASS; mypy **307 files PASS**; baseline validator PASS; offline uv lock
  consistency **31 packages**. Dependency validator PASS_WITH_LIMITATIONS only for the existing
  organization mirror and unapproved LiteLLM/RAGFlow pins, not for a missing DSH artifact SHA.
- Final installed artifact `GET /health`: ok, exact frozen DSH/Node/wire metadata, zero active workers.
- Real Workflow/Flowable unchanged regression: **55 PASS in 166.83s**, no failures/skips, including
  real engine restart, existing S3 and S4 Query/Action/Event cases. No tests or timeouts modified.
- All **32 protected hashes unchanged** before checkpoint, none staged. No push/PR.

TDD public-boundary work exposed and fixed restart receipts missing terminal events and malformed
SSE arrays/null escaping normalization. Terminal delivery now follows receipt persistence; interrupted
Action replay is unknown, never successful or automatically re-executed. Initial missing installer
was a deliberate red test; wrong/tampered artifact checks now pass. No assertion was removed/weakened.

## Rules, decisions, conflicts and limitations

Sources: canonical baseline/ADR priority, frozen Phase 3 pin/public contract, S4 acceptance and
`business-capability.v1.schema.json`. New wire/build details refine the already frozen Gateway
boundary; no new product architecture, permission semantics or ADR exception. No unresolved conflict.
`CONTEXT.md`, protected PROJECT_STATUS/Phase3/spikes, S1–S4 contracts/domain/migrations and Figma
are unchanged. No ORM, middleware, new runtime npm/Python package or candidate model/RAG consumption.

1. This Gate proves direct ToolRuntime conformance, not S5 Agent Builder/Router/Conversation or a
   real business side effect. The two tools are explicitly conformance tools; S4 publication fixture
   evidence is controlled/synthetic while actual Gateway dispatch and platform authorization are real.
2. Single trusted loopback Gateway, TEST environment, Windows x64 builder, Node 24.13.0. No remote
   transport, Linux/macOS qualification, distributed idempotency, multi-process state sharing,
   power-loss durability, capacity/HA, production security audit or customer deployment claim.
3. Soft cancel is cooperative. Hard cancel terminates the owned execution process, not a DSH SDK
   remote single prompt. Unknown Action outcomes do not justify replay or undo an external effect.
   ToolRuntime emits lifecycle only; no real token deltas have been fabricated.
4. Runtime supports 50 ms–30 s execution deadlines and a bounded receipt journal. Operator protects
   state/secret material and supplies Node with its own notices. Full offline runtime distribution
   mirroring remains the existing organization mirror gate; this ZIP needs no npm/source at runtime.
5. No UI changes: no new browser login, visual QA or human visual approval claimed. Existing frontend
   regression passed. S0 mirror/model-pin limitations and frontend size warning are not erased.

## Files and handoff

- `services/dsh-gateway/`: builder/bootstrap/installer, immutable pin, Gateway/worker, tests/runbook.
- `apps/api/agent_platform_api/dsh/`: platform request/result/port, adapter and explicit S4 Provider.
- `contracts/dsh-gateway.v1.md`: versioned identity/result/timeout/cancel/lifecycle wire.
- Third-party manifest/license/notices and `tools/validate_s0.py`: accurate pin/inventory guardrail.
- This task record: acceptance and limitations. Full explicit list: `git diff --name-only e27eda4..HEAD`.

GATE-DSH-01: PASS. All 14 acceptance conditions above are satisfied, with no outstanding Gate blocker.
Implementation checkpoint `85510b0`; this final evidence is a separate local documentation checkpoint.
NEXT READY: S5 Agent Runtime Epic, requiring the owner's separate task. S5 was not started.
